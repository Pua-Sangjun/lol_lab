"""챔피언 3D 모델 경량화 · 캐시 (UI 영역 — 화면 장식, RAG와 무관).

CommunityDragon의 OBJ(텍스트, 챔피언당 1~2MB)는 받는 데 수십 초가 걸리기도 한다(실측: 징크스 2.3MB · 52.9초).
한 번 받은 모델은 작은 바이너리 + WebP 텍스처로 바꿔 static/models/ 에 저장하고, 이후에는 이 서버에서 바로 준다.

    static/models/<챔피언ID>.bin           모든 부품의 정점 · UV · 삼각형 (양자화)
    static/models/<챔피언ID>_<n>.webp      부품별 텍스처 (최대 1024px)

.bin 형식 (little-endian, web/champion3d.js 가 읽는다)
    "RLM1"  u32 부품 수
    부품마다: u32 정점 수, u32 인덱스 수, u32 인덱스 바이트(2|4), f32 위치 최소[3] · 최대[3], f32 UV 최소[2] · 최대[2]
              u16 위치[정점×3] (최소~최대를 0~65535로), u16 UV[정점×2], u16|u32 인덱스   — 각 배열은 4바이트 경계로 맞춘다
법선은 넣지 않는다(브라우저가 계산). 원래 OBJ 대비 약 1/15 크기.

    cached(id)          캐시가 있으면 화면용 모델 정보 {"bin", "parts": [{"name", "tex"}]}
    ensure(id, parts)   없으면 백그라운드로 변환을 시작한다 (Streamlit · FastAPI가 처음 고를 때 부른다)
"""

import io
import json
import logging
import struct
import threading
from pathlib import Path

import numpy as np
from PIL import Image

from ragapp import http

log = logging.getLogger(__name__)

STATIC = Path(__file__).parent / "static" / "models"
URL = "/app/static/models"          # Streamlit 정적 파일 경로 — FastAPI도 같은 경로로 연다
TEX_MAX = 1024

_working: set[str] = set()
_lock = threading.Lock()


def _parse_obj(text: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """OBJ → (정점 위치 N×3, UV N×2, 삼각형 인덱스 M). 위치 · UV 쌍이 같은 정점은 하나로 합친다."""
    positions, uvs, out_pos, out_uv, indices, seen = [], [], [], [], [], {}
    for line in text.splitlines():
        if line.startswith("v "):
            positions.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("vt "):
            uvs.append([float(x) for x in line.split()[1:3]])
        elif line.startswith("f "):
            corners = []
            for token in line.split()[1:]:
                parts = token.split("/")
                key = (int(parts[0]), int(parts[1]) if len(parts) > 1 and parts[1] else 0)
                if key not in seen:
                    seen[key] = len(out_pos)
                    out_pos.append(positions[key[0] - 1])
                    out_uv.append(uvs[key[1] - 1] if key[1] else [0.0, 0.0])
                corners.append(seen[key])
            for i in range(1, len(corners) - 1):   # 다각형은 부채꼴로 삼각형 분할
                indices += [corners[0], corners[i], corners[i + 1]]
    return np.array(out_pos, "<f4"), np.array(out_uv, "<f4"), np.array(indices, "<u4")


def _quantize(values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    low, high = values.min(axis=0), values.max(axis=0)
    span = np.where(high - low == 0, 1, high - low)
    return np.round((values - low) / span * 65535).astype("<u2"), low.astype("<f4"), high.astype("<f4")


def _pad(buffer: bytearray) -> None:
    buffer.extend(b"\0" * (-len(buffer) % 4))


def _encode(meshes: list[tuple[np.ndarray, np.ndarray, np.ndarray]]) -> bytes:
    out = bytearray(b"RLM1" + struct.pack("<I", len(meshes)))
    for pos, uv, idx in meshes:
        qpos, pmin, pmax = _quantize(pos)
        quv, umin, umax = _quantize(uv)
        wide = len(pos) > 65535
        out += struct.pack("<III", len(pos), len(idx), 4 if wide else 2)
        out += pmin.tobytes() + pmax.tobytes() + umin.tobytes() + umax.tobytes()
        for array in (qpos, quv, idx.astype("<u4" if wide else "<u2")):
            out += array.tobytes()
            _pad(out)
    return bytes(out)


def _webp(png: bytes) -> bytes:
    image = Image.open(io.BytesIO(png))
    image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    image.thumbnail((TEX_MAX, TEX_MAX))
    out = io.BytesIO()
    image.save(out, "WEBP", quality=82, method=4)
    return out.getvalue()


def convert(champion_id: str, parts: list[dict]) -> bool:
    """CommunityDragon에서 받아 경량 모델로 저장한다. 성공하면 True."""
    STATIC.mkdir(parents=True, exist_ok=True)
    meshes, manifest, textures = [], [], {}
    for part in parts:
        try:
            meshes.append(_parse_obj(http.get(part["obj"]).text))
        except Exception as error:
            log.warning("모델 부품 실패 %s %s: %s", champion_id, part["name"], error)
            continue
        if not part["tex"]:   # 텍스처가 없는 부품 (설정에 없음)
            manifest.append({"name": part["name"], "tex": ""})
            continue
        if part["tex"] not in textures:
            name = f"{champion_id}_{len(textures)}.webp"
            try:
                (STATIC / name).write_bytes(_webp(http.get(part["tex"]).content))
                textures[part["tex"]] = f"{URL}/{name}"
            except Exception as error:
                log.warning("텍스처 실패 %s: %s", champion_id, error)
                textures[part["tex"]] = ""
        manifest.append({"name": part["name"], "tex": textures[part["tex"]]})
    if not meshes:
        return False
    (STATIC / f"{champion_id}.bin").write_bytes(_encode(meshes))
    # 목록 파일은 마지막에 쓴다 — 이 파일이 있으면 변환이 끝난 것이다
    (STATIC / f"{champion_id}.json").write_text(json.dumps(
        {"bin": f"{URL}/{champion_id}.bin", "parts": manifest}, ensure_ascii=False))
    return True


def cached(champion_id: str) -> dict | None:
    path = STATIC / f"{champion_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def ensure(champion_id: str, parts: list[dict]) -> None:
    """캐시가 없으면 백그라운드에서 변환한다. 이번 화면은 CommunityDragon 원본으로 보여 주고, 다음부터 빨라진다."""
    if not parts or cached(champion_id):
        return
    with _lock:
        if champion_id in _working:
            return
        _working.add(champion_id)

    def work() -> None:
        try:
            convert(champion_id, parts)
        finally:
            with _lock:
                _working.discard(champion_id)

    threading.Thread(target=work, name=f"model-{champion_id}", daemon=True).start()


def model_for_view(champion_id: str, parts: list[dict]) -> dict:
    """화면에 넘길 모델 정보. 캐시가 있으면 경량 모델, 없으면 원본 OBJ 목록(그리고 변환 시작)."""
    hit = cached(champion_id)
    if hit:
        return hit
    ensure(champion_id, parts)
    return {"parts": parts}


VOICES = Path(__file__).parent / "static" / "voices"


def voice_url(champion_id: str) -> str | None:
    """챔피언 선택 대사(scripts/build_voices.py가 받아 둔 .ogg). 없으면 None — 배너에 대사 버튼을 두지 않는다."""
    return f"/app/static/voices/{champion_id}.ogg" if (VOICES / f"{champion_id}.ogg").exists() else None


ICONS = Path(__file__).parent / "static" / "icons"


def icon_url(item: dict) -> str:
    """챔피언 아이콘. scripts/build_icons.py가 만든 작은 WebP(개당 수 KB)가 있으면 그것, 없으면 Data Dragon 원본(20~40KB)."""
    return f"/app/static/icons/{item['id']}.webp" if (ICONS / f"{item['id']}.webp").exists() else item["icon"]
