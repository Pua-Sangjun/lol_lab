"""자주 쓰는 외부 문서를 미리 모아 색인한다 — 처음 묻는 질문의 대기 시간을 줄인다.

    python scripts/prefetch_docs.py            # 전체 챔피언 (이미 모은 것은 건너뜀)
    python scripts/prefetch_docs.py Ahri Jinx  # 일부만

챔피언마다 배경 이야기 · 최근 패치 노트 · 출신 지역 문서를 받는다(collector.prefetch). LLM은 쓰지 않고, 임베딩만 쓴다.
새 패치가 나오면 '최근 패치' 캐시 키가 바뀌므로 다시 실행하면 새 패치만 더 받는다.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ragapp import collector, domain  # noqa: E402


def main() -> None:
    items = domain.items_by_id()
    targets = sys.argv[1:] or sorted(items, key=lambda i: items[i]["name"])
    started, total_chunks, failed = time.time(), 0, []
    for n, item_id in enumerate(targets, start=1):
        try:
            result = collector.prefetch(items[item_id])
        except Exception as error:
            failed.append(item_id)
            print(f"  {n}/{len(targets)} {items[item_id]['name']} 실패: {error}", flush=True)
            continue
        total_chunks += result["new_chunks"]
        print(f"  {n}/{len(targets)} {items[item_id]['name']} — 새 문서 {len(result['kept'])}건 · {result['new_chunks']}청크", flush=True)
    print(f"끝 — 새 청크 {total_chunks}개 · {time.time() - started:.0f}초 · 실패 {len(failed)}명: {', '.join(failed) or '없음'}")


if __name__ == "__main__":
    main()
