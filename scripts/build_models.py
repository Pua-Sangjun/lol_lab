"""챔피언 3D 모델 목록 만들기 (화면 장식 — RAG와 무관). 새 챔피언이 나오면 다시 실행한다.

    python scripts/build_models.py                    # 전체 모델 목록
    python scripts/build_models.py Ahri Ashe          # 일부 챔피언만 (기존 결과에 합친다)
    python scripts/build_models.py --cache            # 경량 모델(static/models/)을 미리 만들어 둔다 — 없는 것만
    python scripts/build_models.py --cache Ahri Ashe  #   일부만

출처: CommunityDragon (게임 파일을 풀어 공개하는 커뮤니티 프로젝트, Riot "Legal Jibber Jabber" 정책을 따른다)
    - game/data/characters/<챔피언>/skins/skin0.bin.json  기본 스킨 설정
          simpleSkin            → 모델 폴더 (예: kaisa_base.skn → kaisa_base/)
          initialSubmeshToHide  → 게임에서 처음에 숨기는 부품 (변신 · 스킬 전용 부품 등)
          materialOverride      → 부품별 텍스처
          texture               → 기본 텍스처
    - game/assets/characters/<챔피언>/skins/base/<모델 폴더>/*.obj   부품별 3D 모델 (기본 자세)

결과: data/models.json — {챔피언 ID: [{"name", "obj", "tex"}]}   모델을 못 찾은 챔피언은 빠진다(화면은 스플래시만 보인다).
"""

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # ragapp · assets3d

from ragapp import domain, http  # noqa: E402
from ragapp.config import settings  # noqa: E402

RAW = "https://raw.communitydragon.org/latest/game"


def tex_url(path: str) -> str:
    """'assets/characters/kaisa/skins/base/kaisa_base_tx_cm.tex' → 공개된 PNG 주소"""
    return f"{RAW}/{path.lower().removesuffix('.tex')}.png"


def listing(url: str) -> list[str]:
    return [unquote(h) for h in re.findall(r'href="([^"?#/][^"?#]*)"', http.get(url).text) if not h.startswith("http")]


def material_texture(skin: dict, material: str | None) -> str | None:
    """재질 정의(StaticMaterialDef)에서 기본 색 텍스처를 찾는다. 같은 설정 파일에 없으면 None."""
    if not material:
        return None
    definition = skin.get(material)
    if not isinstance(definition, dict):
        return None
    samplers = definition.get("samplerValues", [])
    for sampler in samplers:
        name = (sampler.get("TextureName") or sampler.get("textureName") or "").lower()
        path = sampler.get("texturePath") or sampler.get("TexturePath")
        low = (path or "").lower()
        if not path or "shared/materials" in low or "mask" in low or "msk" in low:   # 공용 검정 · 흰색 · 마스크는 색 텍스처가 아니다
            continue
        if name in ("diffuse_texture", "diffuse", "maintexture", "main_texture", "texture") or (
                "_tx_cm" in path.lower() and ("diffuse" in name or "main" in name)):
            return path
    return next((sv.get("texturePath") or sv.get("TexturePath") for sv in samplers
                 if "_tx_cm" in (sv.get("texturePath") or sv.get("TexturePath") or "").lower()), None)


def model_parts(champion: dict) -> list[dict]:
    """부품 목록과 부품별 텍스처. 텍스처는 게임 설정 순서대로 찾는다:
    ① 부품 재정의(texture / Material) ② 기본(texture / Material) ③ 챔피언 이름과 정확히 맞는 기본 텍스처 파일.
    (이름 일부만 겹치는 텍스처를 고르면 니코 · 이렐리아처럼 다른 부품의 텍스처가 붙는다)"""
    slug = champion["id"].lower()
    skin = http.get_json(f"{RAW}/data/characters/{slug}/skins/skin0.bin.json")
    props = next(v["skinMeshProperties"] for v in skin.values()
                 if isinstance(v, dict) and "skinMeshProperties" in v)
    folder = props["simpleSkin"].lower().rsplit("/", 1)
    base_dir, model_dir = folder[0].removeprefix("assets/"), folder[1].removesuffix(".skn")
    hidden = {h.lower() for h in re.split(r"[,\s]+", props.get("initialSubmeshToHide", "")) if h}
    overrides = {}
    for o in props.get("materialOverride", []):
        if o.get("submesh"):
            tex = o.get("texture") or material_texture(skin, o.get("Material") or o.get("material"))
            if tex:
                overrides[o["submesh"].lower()] = tex

    pngs = [f for f in listing(f"{RAW}/assets/{base_dir}/") if f.endswith(".png")]
    default = props.get("texture") or material_texture(skin, props.get("Material") or props.get("material"))
    if default:
        main_tex = tex_url(default)
    else:
        exact = [f"{slug}_base_tx_cm.png", f"{slug}_tx_cm.png", f"{model_dir}_tx_cm.png"]
        guess = next((f for f in exact if f in pngs), None)
        if not guess:   # 이름 규칙에서 벗어난 텍스처 (예: evelynn_base_cm_tx3_v03.png)
            skip = ("loadscreen", "mask", "msk", "shade", "glow", "scroll", "ramp", "fresnel", "_fx", "particle")
            loose = sorted((f for f in pngs if f.startswith(slug) and ("tx" in f or "_cm" in f)
                            and not any(x in f for x in skip)), key=lambda f: ("base" not in f, len(f)))
            guess = loose[0] if loose else None
        main_tex = f"{RAW}/assets/{base_dir}/{guess}" if guess else ""

    parts = []
    for obj in (f for f in listing(f"{RAW}/assets/{base_dir}/{model_dir}/") if f.endswith(".obj")):
        name = obj.removesuffix(".obj")
        if name.lower() in hidden:
            continue
        if name.lower() in overrides:
            tex = tex_url(overrides[name.lower()])
        else:
            own = f"{slug}_base_{name.lower()}_tx_cm.png"   # 부품 이름과 정확히 같은 텍스처만 (예: ahri_base_tails_tx_cm)
            tex = f"{RAW}/assets/{base_dir}/{own}" if own in pngs else main_tex
        parts.append({"name": name, "obj": f"{RAW}/assets/{base_dir}/{model_dir}/{obj}", "tex": tex})
    return parts


def build_cache(only: set[str]) -> None:
    """경량 모델을 미리 만든다. 처음 고를 때 기다리지 않게 하려는 것이다 (assets3d.py)."""
    import assets3d

    models = json.loads((settings.data_dir / "models.json").read_text())
    targets = [cid for cid in models if (not only or cid in only) and not assets3d.cached(cid)]
    print(f"경량 모델 만들기: {len(targets)}명 (이미 있는 것은 건너뜀)")
    for n, cid in enumerate(targets, start=1):
        ok = assets3d.convert(cid, models[cid])
        print(f"  {n}/{len(targets)} {cid} {'완료' if ok else '실패'}", flush=True)


def main() -> None:
    path = settings.data_dir / "models.json"
    if "--cache" in sys.argv:
        build_cache(set(sys.argv[1:]) - {"--cache"})
        return
    only = set(sys.argv[1:])
    champions = [c for c in domain.load_items() if not only or c["id"] in only]
    models = json.loads(path.read_text()) if only and path.exists() else {}
    missing = []
    for n, champion in enumerate(champions, start=1):
        try:
            parts = model_parts(champion)
        except Exception as error:  # 모델이 없거나 구조가 다른 챔피언은 건너뛴다
            parts, reason = [], str(error)[:60]
        else:
            reason = "부품 없음"
        if parts:
            models[champion["id"]] = parts
        else:
            missing.append(f"{champion['name']}({reason})")
        if n % 20 == 0:
            print(f"  {n}/{len(champions)}", flush=True)
    path.write_text(json.dumps(models, ensure_ascii=False, indent=1))
    print(f"저장: data/models.json — 모델 {len(models)}명 · 이번에 못 찾음 {len(missing)}명")
    if missing:
        print("  못 찾은 챔피언:", ", ".join(missing))


if __name__ == "__main__":
    main()
