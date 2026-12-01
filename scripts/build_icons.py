"""챔피언 아이콘을 화면 크기에 맞춘 작은 WebP로 바꿔 static/icons/ 에 저장한다.

    python scripts/build_icons.py            # 전체 (이미 만든 것은 건너뜀)
    python scripts/build_icons.py --force    # 다시 만들기

Data Dragon 아이콘은 120px PNG(개당 20~40KB)인데 화면에서는 28~56px로만 쓴다.
96px WebP(고해상도 화면에서 48px까지 선명)로 바꾸면 개당 수 KB — 웹 화면 첫 로딩의 대부분(아이콘 1.3MB)이 줄어든다.
Riot 자산이라 저장소 · 제출물에는 넣지 않는다(static/ 은 .gitignore). 없으면 화면은 Data Dragon 원본을 쓴다.
"""

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from ragapp import domain, http  # noqa: E402

ICONS = ROOT / "static" / "icons"
SIZE = 96


def main() -> None:
    ICONS.mkdir(parents=True, exist_ok=True)
    force = "--force" in sys.argv
    before = after = made = 0
    failed = []
    for item in domain.load_items():
        out = ICONS / f"{item['id']}.webp"
        if out.exists() and not force:
            continue
        try:
            png = http.get(item["icon"]).content
        except Exception as error:
            failed.append(item["id"])
            print(f"  {item['id']} 실패: {error}", flush=True)
            continue
        image = Image.open(io.BytesIO(png)).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, "WEBP", quality=82, method=6)
        out.write_bytes(buffer.getvalue())
        before, after, made = before + len(png), after + buffer.tell(), made + 1
    if made:
        print(f"아이콘 {made}개: {before / 1024:.0f}KB → {after / 1024:.0f}KB ({after / before:.0%})")
    print(f"끝 — 실패 {len(failed)}개 {failed or ''}")


if __name__ == "__main__":
    main()
