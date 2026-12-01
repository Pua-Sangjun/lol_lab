"""움직이는 챔피언 3D 모델 만들기 — 무기를 든 대기 동작 (화면 장식, RAG와 무관).

    .tools-venv/bin/python scripts/build_animated.py              # 전체 (이미 만든 것은 건너뜀)
    .tools-venv/bin/python scripts/build_animated.py Jinx Ahri    # 일부만
    .tools-venv/bin/python scripts/build_animated.py --force      # 전부 다시

준비: 이 컴퓨터에 League of Legends 가 설치되어 있어야 한다 (기본 /Applications, LOL_DIR 환경변수로 바꿀 수 있다).
      도구는 별도 환경(.tools-venv)에 설치한다: pyritofile · xxhash · pyzstd

하는 일
    1. 설치된 게임의 챔피언 묶음(Champions/<챔피언>.wad.client)에서 기본 스킨의 3개 파일만 꺼낸다.
       파일 경로는 CommunityDragon의 스킨 설정(skin0.bin.json · animations/skin0.bin.json)에서 얻는다.
         .skn  모델 (정점마다 뼈 4개 · 가중치)
         .skl  뼈대 (뼈의 기본 자세 · 역바인드 행렬)
         .anm  대기 동작 (idle)
    2. 셋을 합쳐 glTF 2.0 바이너리(.glb)로 저장한다: 뼈대 + 스킨 + 대기 애니메이션 1개.
       게임 설정에서 처음에 숨기는 부품(변신 · 스킬 전용)은 넣지 않는다 (data/models.json 의 부품 목록).
       텍스처는 이미 만든 WebP(static/models/<챔피언>_n.webp)를 쓴다 — 재질 이름 = 부품 이름.

결과: static/models/<챔피언>.glb, static/models/<챔피언>.json 에 "glb" 항목 추가 (화면은 glb가 있으면 그것을 쓴다).
이용 조건: Riot "Legal Jibber Jabber" 비상업 팬 프로젝트 범위. 추출한 파일은 저장소 · 제출물에 넣지 않는다.
"""

import json
import os
import re
import struct
import sys
import time
from pathlib import Path

import numpy as np
import pyzstd
import requests
import xxhash
from pyritofile import anm as anm_mod
from pyritofile import skl as skl_mod
from pyritofile import skn as skn_mod

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "static" / "models"
LOL_DIR = Path(os.getenv("LOL_DIR", "/Applications/League of Legends.app/Contents/LoL/Game"))
CDRAGON = "https://raw.communitydragon.org/latest/game/data/characters"
session = requests.Session()
session.headers["User-Agent"] = "RiftLab/0.3 python-requests"


# ── 1. 설치된 게임에서 파일 꺼내기 ─────────────────────────────────────

def wad_reader(wad_path: Path):
    f = open(wad_path, "rb")
    head = f.read(272)
    count = struct.unpack_from("<I", head, 268)[0]
    toc = f.read(count * 32)
    entries = {}
    for k in range(count):
        h, off, csize, size, typ = struct.unpack_from("<QIIIB", toc, k * 32)
        entries[h] = (off, csize, typ & 0xF)

    def read(path: str) -> bytes | None:
        e = entries.get(xxhash.xxh64(path.lower().encode()).intdigest())
        if not e:
            return None
        off, csize, typ = e
        f.seek(off)
        raw = f.read(csize)
        if typ == 3:
            return pyzstd.decompress(raw)
        if typ == 0:
            return raw
        raise ValueError(f"지원하지 않는 압축 유형 {typ}")
    return read, f.close


def asset_paths(slug: str) -> dict:
    skin = session.get(f"{CDRAGON}/{slug}/skins/skin0.bin.json", timeout=60).json()
    props = next(v["skinMeshProperties"] for v in skin.values() if isinstance(v, dict) and "skinMeshProperties" in v)
    anim = session.get(f"{CDRAGON}/{slug}/animations/skin0.bin.json", timeout=60).json()
    idle = graph_idle(anim)
    if not idle:
        anms = sorted(set(re.findall(r'"(assets/[^"]+\.anm)"', json.dumps(anim), re.I)), key=lambda p: (len(p), p))
        idle = pick_idle(anms)
    return {"skl": props["skeleton"], "skn": props["simpleSkin"], "anm": idle,
            "skin_scale": float(props.get("skinScale", 1.0) or 1.0)}


def graph_idle(anim: dict) -> str | None:
    """동작 설정(mClipDataMap)에서 게임이 대기 동작으로 쓰는 클립(Idle1 / Idle1_Base / Idle)의 파일.
    파일 이름만으로 고르면 벨베스처럼 스킬 끝 동작(qspell1_out_idle)이 잡히기도 한다."""
    graph = next((v for v in anim.values() if isinstance(v, dict) and "mClipDataMap" in v), None)
    if not graph:
        return None
    clips = {str(k).lower(): v for k, v in graph["mClipDataMap"].items()}
    for name in ("idle1_base", "idle1", "idle_base", "idle", "idle01", "idle1_a"):
        clip = clips.get(name)
        path = json.dumps(clip) if clip else ""
        found = re.findall(r'"mAnimationFilePath": "([^"]+\.anm)"', path, re.I)
        if found:
            return found[0]
    return None


def pick_idle(anms: list[str]) -> str | None:
    """대기 동작 고르기: idle1 → idle → 아무 것도 없으면 None (정지 자세)."""
    names = [(a, a.rsplit("/", 1)[-1].lower()) for a in anms]
    for test in (lambda n: re.search(r"_idle_?0?1\.anm$", n) and "_in" not in n,
                 lambda n: re.search(r"_idle\d*\.anm$", n) and "_in" not in n,
                 lambda n: "idle" in n and "_in" not in n and "turn" not in n):
        hits = [a for a, n in names if test(n)]
        if hits:
            return hits[0]
    return None


# ── 2. glTF 만들기 ──────────────────────────────────────────────────

def trs_matrix(t, r, s) -> np.ndarray:
    x, y, z, w = r.x, r.y, r.z, r.w
    rot = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    m = np.eye(4)
    m[:3, :3] = rot * np.array([s.x, s.y, s.z])
    m[:3, 3] = [t.x, t.y, t.z]
    return m


class Glb:
    def __init__(self):
        self.bin = bytearray()
        self.buffer_views, self.accessors = [], []

    def add(self, array: np.ndarray, component: int, kind: str, target: int | None = None,
            normalized: bool = False, minmax: bool = False) -> int:
        self.bin.extend(b"\0" * (-len(self.bin) % 4))
        view = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": array.nbytes}
        if target:
            view["target"] = target
        self.bin.extend(array.tobytes())
        self.buffer_views.append(view)
        acc = {"bufferView": len(self.buffer_views) - 1, "componentType": component,
               "count": int(array.shape[0]), "type": kind}
        if normalized:
            acc["normalized"] = True
        if minmax:
            acc["min"] = [float(v) for v in np.atleast_1d(array.min(axis=0))]
            acc["max"] = [float(v) for v in np.atleast_1d(array.max(axis=0))]
        self.accessors.append(acc)
        return len(self.accessors) - 1

    def write(self, gltf: dict, path: Path) -> int:
        gltf["buffers"] = [{"byteLength": len(self.bin)}]
        gltf["bufferViews"] = self.buffer_views
        gltf["accessors"] = self.accessors
        js = json.dumps(gltf, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        self.bin.extend(b"\0" * (-len(self.bin) % 4))
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        out = struct.pack("<III", 0x46546C67, 2, total)
        out += struct.pack("<II", len(js), 0x4E4F534A) + js
        out += struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin)
        path.write_bytes(out)
        return total


F32, U16, U8, U32 = 5126, 5123, 5121, 5125


def sample_track(keys: dict[int, list[float]], frames: int, rotation: bool) -> np.ndarray:
    """키프레임만 있는 트랙을 매 프레임 값으로 채운다.
    압축된 동작(트리스타나 등)은 키프레임이 듬성듬성해서, 앞 값을 그대로 두면 멈췄다 튀는 것처럼 보인다
    → 사이 프레임은 보간한다 (위치 · 크기는 선형, 회전은 구면 선형)."""
    ks = sorted(keys)
    vals = np.array([keys[k] for k in ks], "f8")
    if rotation:
        for i in range(1, len(vals)):   # 가까운 쪽으로 돌도록 부호를 맞춘다
            if np.dot(vals[i], vals[i - 1]) < 0:
                vals[i] = -vals[i]
    # 키 사이는 직선이 아니라 곡선(Catmull-Rom 방식 Hermite)으로 잇는다 — 게임도 곡선으로 잇는다.
    # 직선으로 이으면 키마다 움직이는 방향 · 속도가 확 바뀌어 딱딱하게 보인다(트리스타나).
    # 접선 = 앞뒤 키의 변화량 / 시간 차. 처음 · 끝 키가 같으면(반복 동작) 접선도 반대쪽 끝에서 이어 받는다.
    ts = np.array(ks, "f8")
    n = len(ks)
    looped = n > 2 and np.allclose(vals[0], vals[-1], atol=1e-4)
    tangents = np.zeros_like(vals)
    for k in range(n):
        if 0 < k < n - 1:
            prev, nxt, dt = vals[k - 1], vals[k + 1], ts[k + 1] - ts[k - 1]
        elif looped:   # 0번 키와 마지막 키는 같은 순간 — 마지막 직전 키와 1번 키 사이 기울기
            prev, nxt, dt = vals[n - 2], vals[1], (ts[n - 1] - ts[n - 2]) + (ts[1] - ts[0])
        else:
            continue   # 반복이 아니면 끝에서는 멈춘다(접선 0)
        tangents[k] = (nxt - prev) / max(dt, 1e-9)
    out = np.empty((frames, vals.shape[1]), "f8")
    for f in range(frames):
        i = int(np.searchsorted(ks, f, side="right"))
        if i == 0 or i == n:   # 첫 키 이전 · 마지막 키 이후는 그 값 유지
            out[f] = vals[0 if i == 0 else -1]
            continue
        h = ts[i] - ts[i - 1]
        t = (f - ts[i - 1]) / h
        t2, t3 = t * t, t * t * t
        out[f] = ((2 * t3 - 3 * t2 + 1) * vals[i - 1] + (t3 - 2 * t2 + t) * h * tangents[i - 1]
                  + (-2 * t3 + 3 * t2) * vals[i] + (t3 - t2) * h * tangents[i])
        if rotation:
            out[f] /= max(np.linalg.norm(out[f]), 1e-9)
    return out.astype("<f4")


def build_glb(skn_bytes: bytes, skl_bytes: bytes, anm_bytes: bytes | None, visible: set[str], out: Path) -> dict:
    skel = skl_mod.SKL(); skel.read("", raw=skl_bytes)
    mesh = skn_mod.SKN(); mesh.read("", raw=skn_bytes)
    joints = skel.joints
    glb = Glb()

    # 뼈 노드 (기본 자세)
    nodes = []
    for j in joints:
        nodes.append({"name": j.name,
                      "translation": [j.local_translate.x, j.local_translate.y, j.local_translate.z],
                      "rotation": [j.local_rotate.x, j.local_rotate.y, j.local_rotate.z, j.local_rotate.w],
                      "scale": [j.local_scale.x, j.local_scale.y, j.local_scale.z]})
    for j in joints:
        if j.parent >= 0:
            nodes[j.parent].setdefault("children", []).append(j.id)
    roots = [j.id for j in joints if j.parent < 0]

    # 정점 (모든 부품이 같은 정점 배열을 쓴다)
    verts = mesh.vertices
    pos = np.array([[v.position.x, v.position.y, v.position.z] for v in verts], "<f4")
    uv = np.array([[v.uv.x, v.uv.y] for v in verts], "<f4")
    influence_map = list(skel.influences)
    jnt = np.array([[influence_map[i] if i < len(influence_map) else 0 for i in v.influences] for v in verts], "<u2")
    wgt = np.array([v.weights for v in verts], "<f4")
    wgt /= np.maximum(wgt.sum(axis=1, keepdims=True), 1e-6)
    wgt_u8 = np.round(wgt * 255).astype("<u1")
    joint_type = U8 if len(joints) < 256 else U16
    a_pos = glb.add(pos, F32, "VEC3", 34962, minmax=True)
    a_uv = glb.add(uv, F32, "VEC2", 34962)
    a_jnt = glb.add(jnt.astype("<u1" if joint_type == U8 else "<u2"), joint_type, "VEC4", 34962)
    a_wgt = glb.add(wgt_u8, U8, "VEC4", 34962, normalized=True)

    primitives, materials = [], []
    indices = np.array(mesh.indices, "<u4")
    for sm in mesh.submeshes:
        if visible and sm.name.lower() not in visible:
            continue   # 게임에서 처음에 숨기는 부품
        idx = indices[sm.index_start: sm.index_start + sm.index_count]
        idx = idx.astype("<u2" if len(verts) < 65536 else "<u4")
        a_idx = glb.add(idx, U16 if idx.dtype == np.dtype("<u2") else U32, "SCALAR", 34963)
        materials.append({"name": sm.name, "doubleSided": True,
                          "pbrMetallicRoughness": {"metallicFactor": 0.05, "roughnessFactor": 0.75}})
        primitives.append({"attributes": {"POSITION": a_pos, "TEXCOORD_0": a_uv, "JOINTS_0": a_jnt, "WEIGHTS_0": a_wgt},
                           "indices": a_idx, "material": len(materials) - 1})
    if not primitives:
        raise ValueError("보이는 부품이 없습니다")

    ibm = np.array([trs_matrix(j.ibind_translate, j.ibind_rotate, j.ibind_scale).T.reshape(-1) for j in joints], "<f4")
    a_ibm = glb.add(ibm, F32, "MAT4")
    mesh_node = len(nodes)
    nodes.append({"name": "body", "mesh": 0, "skin": 0})
    gltf = {
        "asset": {"version": "2.0", "generator": "RiftLab build_animated.py"},
        "scene": 0,
        "scenes": [{"nodes": roots + [mesh_node]}],
        "nodes": nodes,
        "meshes": [{"name": "body", "primitives": primitives}],
        "materials": materials,
        "skins": [{"joints": [j.id for j in joints], "inverseBindMatrices": a_ibm}],
    }

    # 대기 애니메이션
    frames = 0
    if anm_bytes:
        clip = anm_mod.ANM(); clip.read("", raw=anm_bytes)
        # 길이는 마지막 키프레임으로 정한다. 압축 동작(r3d2canm)은 pyritofile의 duration이 실제보다 fps(1초)만큼 길어
        # 그대로 쓰면 반복마다 1초씩 멈춘다(트리스타나). 압축 안 된 동작은 마지막 키 = duration - 1 이라 결과가 같다
        last_key = max((k for t in clip.tracks for k in t.poses), default=clip.duration - 1)
        frames = int(round(last_key)) + 1
        by_hash = {t.joint_hash: t for t in clip.tracks}
        times = np.arange(frames, dtype="<f4") / np.float32(clip.fps)
        a_time = glb.add(times.reshape(-1, 1), F32, "SCALAR", minmax=True)
        channels, samplers = [], []
        for j in joints:
            track = by_hash.get(j.hash)
            if not track:
                continue
            for path, attr, size, bind in (("translation", "translate", 3, j.local_translate),
                                           ("rotation", "rotate", 4, j.local_rotate),
                                           ("scale", "scale", 3, j.local_scale)):
                known = {f: getattr(p, attr) for f, p in track.poses.items() if getattr(p, attr) is not None}
                as_list = lambda v: [v.x, v.y, v.z, v.w] if size == 4 else [v.x, v.y, v.z]
                arr = sample_track({f: as_list(v) for f, v in known.items()} or {0: as_list(bind)}, frames, size == 4)
                samplers.append({"input": a_time, "output": glb.add(arr, F32, "VEC4" if size == 4 else "VEC3"),
                                 "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": j.id, "path": path}})
        gltf["animations"] = [{"name": "idle", "channels": channels, "samplers": samplers}]

    size = glb.write(gltf, out)
    return {"bytes": size, "vertices": len(verts), "joints": len(joints), "frames": frames}


# ── 3. 실행 ─────────────────────────────────────────────────────────

def convert(champion_id: str, models: dict) -> str:
    slug = champion_id.lower()
    wad = LOL_DIR / "DATA" / "FINAL" / "Champions" / f"{champion_id}.wad.client"
    manifest_path = MODELS / f"{champion_id}.json"
    if not wad.exists():
        return "게임 파일 없음"
    if not manifest_path.exists():
        return "경량 모델(텍스처) 없음 — build_models.py --cache 먼저"
    paths = asset_paths(slug)
    read, close = wad_reader(wad)
    try:
        skn_b, skl_b = read(paths["skn"]), read(paths["skl"])
        anm_b = read(paths["anm"]) if paths["anm"] else None
    finally:
        close()
    if not skn_b or not skl_b:
        return "모델 · 뼈대 파일을 찾지 못함"
    visible = {p["name"].lower() for p in models.get(champion_id, [])}
    info = build_glb(skn_b, skl_b, anm_b, visible, MODELS / f"{champion_id}.glb")
    manifest = json.loads(manifest_path.read_text())
    manifest["glb"] = f"/app/static/models/{champion_id}.glb"
    manifest["skinScale"] = paths["skin_scale"]   # 게임에서 모델에 곱하는 크기 — 챔피언 간 실제 크기 비율
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False))
    anim = f"대기 {info['frames']}프레임" if info["frames"] else "애니메이션 없음(정지)"
    return f"완료 {info['bytes'] / 1024:.0f}KB · 뼈 {info['joints']} · {anim}"


def main() -> None:
    models = json.loads((ROOT / "data" / "models.json").read_text())
    force = "--force" in sys.argv          # 이미 만든 것도 다시 만든다 (대기 동작 고르는 규칙을 바꿨을 때)
    only = set(sys.argv[1:]) - {"--force"}
    targets = [cid for cid in models if (not only or cid in only)
               and (only or force or not (MODELS / f"{cid}.glb").exists())]
    print(f"움직이는 모델 만들기: {len(targets)}명")
    failed = []
    for n, cid in enumerate(targets, start=1):
        try:
            result = convert(cid, models)
        except Exception as error:
            result = f"실패: {error}"
        if not result.startswith("완료"):
            failed.append(cid)
        print(f"  {n}/{len(targets)} {cid} {result}", flush=True)
        time.sleep(0.3)   # CommunityDragon 설정 JSON 호출 간격
    print(f"끝 — 실패 {len(failed)}명: {', '.join(failed) or '없음'}")


if __name__ == "__main__":
    main()
