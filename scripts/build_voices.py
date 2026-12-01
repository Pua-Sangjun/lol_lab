"""챔피언 선택 대사(한국어 음성)를 받아 static/voices/ 에 저장한다 — 챔피언을 고르면 배너에서 한 번 재생한다.

    python scripts/build_voices.py            # 전체 (이미 받은 것은 건너뜀)
    python scripts/build_voices.py Ahri Jinx  # 일부만

음성: CommunityDragon의 게임 클라이언트 데이터(ko_kr champion-choose-vo, 챔피언 번호.ogg).
챔피언 번호(아리 = 103)는 Data Dragon champion.json의 key. Riot 자산이라 저장소 · 제출물에는 넣지 않는다(static/ 은 .gitignore).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ragapp import domain, http  # noqa: E402

DDRAGON = "https://ddragon.leagueoflegends.com"
VO = "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/ko_kr/v1/champion-choose-vo"
VOICES = ROOT / "static" / "voices"


def main() -> None:
    VOICES.mkdir(parents=True, exist_ok=True)
    version = http.get_json(f"{DDRAGON}/api/versions.json")[0]
    keys = {cid: c["key"] for cid, c in http.get_json(f"{DDRAGON}/cdn/{version}/data/ko_KR/champion.json")["data"].items()}
    items = domain.items_by_id()
    targets = sys.argv[1:] or sorted(items)
    done, skipped, failed = 0, 0, []
    for n, cid in enumerate(targets, start=1):
        out = VOICES / f"{cid}.ogg"
        if out.exists():
            skipped += 1
            continue
        if cid not in keys:
            failed.append(cid)
            continue
        try:
            out.write_bytes(http.get(f"{VO}/{keys[cid]}.ogg").content)
            done += 1
        except Exception as error:
            failed.append(cid)
            print(f"  {cid} 실패: {error}", flush=True)
        if n % 20 == 0:
            print(f"  {n}/{len(targets)}", flush=True)
    size = sum(p.stat().st_size for p in VOICES.glob("*.ogg")) / 1024 / 1024
    print(f"끝 — 새로 받음 {done} · 이미 있음 {skipped} · 실패 {len(failed)} {failed or ''} · 전체 {size:.1f}MB")


if __name__ == "__main__":
    main()
