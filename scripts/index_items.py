"""항목 메타데이터 색인 (F2001 · F2002).

    python scripts/index_items.py            # 색인
    python scripts/index_items.py --show 아리     # 챔피언 1명의 색인 텍스트 확인 (검증 4.1)

청크 ID를 항목 ID로 고정하므로 여러 번 실행해도 청크 수가 늘지 않는다.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ragapp import domain, store  # noqa: E402
from ragapp.config import MissingKeyError  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--show", metavar="이름", help="이 이름이 들어간 챔피언의 색인 텍스트를 출력")
    args = parser.parse_args()

    items = domain.load_items()
    if not items:
        sys.exit("data/champions.json 이 없습니다. 먼저 python scripts/build_items.py 를 실행하세요.")

    if args.show:
        for item in items:
            if args.show in item["name"]:
                print(domain.item_text(item))
                print("-" * 40)
        return

    print(f"로드한 항목      : {len(items)}건")
    print(f"색인 전 청크 수  : {store.count(store.META)}")
    try:
        total = store.index_items(items)
    except MissingKeyError:
        sys.exit(".env 에 GMS_KEY가 없습니다. 키를 넣고 다시 실행하세요.")
    print(f"색인 후 청크 수  : {total}   (항목 수와 같아야 하고, 다시 실행해도 늘지 않아야 한다)")


if __name__ == "__main__":
    main()
