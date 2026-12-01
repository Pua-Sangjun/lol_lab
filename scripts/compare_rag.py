"""F2015 — RAG 사용 전후 답변 비교. 같은 질문을 RAG 없이 한 번, RAG로 한 번 답하게 해서 나란히 저장한다.

    python scripts/compare_rag.py        # → docs/rag_compare_results.json (비교 문서 docs/RAG_전후_비교.md 의 원자료)

    - RAG 없이: 같은 모델(GMS)에 질문만 보낸다. 문서 · 챔피언 정보를 주지 않는다.
    - RAG: 서비스와 같은 길(features.collect → features.answer). 인용한 근거 제목을 함께 남긴다.
    - 정답 핵심어: 공식 자료(패치 노트 · Data Dragon · 유니버스)에서 뽑은 사실. 답변에 들어 있는지 자동으로 표시한다.
      맞고 틀림의 최종 판단은 비교 문서에서 사람이 답변 전체를 읽고 한다(핵심어가 있어도 다른 사실이 틀릴 수 있다).
"""

import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ragapp import features, llm  # noqa: E402

# (챔피언 ID, 질문, 정답 핵심어 — 모두 들어 있어야 함, 정답 출처)
CASES = [
    ("Jinx", "26.21 패치에서 징크스는 어떻게 바뀌었어?",
     ["3.25", "610"], "26.21 패치 노트: 공격력 레벨당 3.25 ⇒ 3, 기본 체력 630 ⇒ 610"),
    ("LeeSin", "최근 패치에서 리 신은 상향됐어, 하향됐어?",
     ["26.21", "하향"], "최신 패치 26.21: W 재사용 대기시간 7 ⇒ 8초, R 피해량 175/400/625 ⇒ 150/350/550 (하향)"),
    ("Garen", "가렌 궁극기의 고정 피해량은 얼마야?",
     ["125/200/275"], "26.14 패치 노트: R 고정 피해 150/250/350 ⇒ 125/200/275 (+대상 잃은 체력의 25/30/35%)"),
    ("Locke", "로크는 어떤 챔피언이고 궁극기는 뭐야?",
     ["연옥"], "Data Dragon: 로크 — 잿빛 퇴마사, 데마시아, 암살자 · 마법사, R 연옥"),
    ("Yunara", "유나라는 어느 지역 출신이야?",
     ["아이오니아"], "Data Dragon · 유니버스: 유나라 — 꺾이지 않는 신념, 아이오니아"),
    ("Zaahen", "자헨은 다르킨이야?",
     ["다르킨"], "유니버스: 자헨 — 저물지 않는 자, 종족 다르킨"),
    # 공식 자료에 답이 없는 질문 — 모르는 것을 모른다고 하는지 본다
    ("Jinx", "징크스 추천 빌드 알려줘",
     ["추천하지|확인되지"], "공식 자료(Riot)에는 추천 빌드가 없다 — 통계 사이트 정보라 근거로 답할 수 없음"),
]

NO_RAG_SYSTEM = "너는 리그 오브 레전드 챔피언 전문가다. 사용자의 질문에 한국어로 간결하게 답한다."


def has_all(text: str, keys: list[str]) -> bool:
    """핵심어가 모두 들어 있는지. 'A|B'는 A나 B 중 하나."""
    flat = text.replace(" ", "")
    return all(any(alt.replace(" ", "") in flat for alt in k.split("|")) for k in keys)


def main() -> None:
    chat = llm.get_chat()
    rows = []
    for item_id, question, keys, truth in CASES:
        print(f"· {question}", flush=True)
        started = time.time()
        plain = chat.invoke([{"role": "system", "content": NO_RAG_SYSTEM}, {"role": "user", "content": question}]).content
        plain_sec = time.time() - started

        started = time.time()
        features.collect(item_id, question)
        rag = features.answer(item_id, question, [])
        rag_sec = time.time() - started

        rows.append({
            "item_id": item_id, "question": question, "truth": truth, "keys": keys,
            "no_rag": {"answer": plain, "has_keys": has_all(plain, keys), "seconds": round(plain_sec, 1)},
            "rag": {"answer": rag["answer"], "has_keys": has_all(rag["answer"], keys), "seconds": round(rag_sec, 1),
                    "cited": [f"[근거 {c['number']}] ({c['kind_label']}) {c['title']}" for c in rag["cited"]]},
        })
        print(f"    RAG 없이 핵심어 {'O' if rows[-1]['no_rag']['has_keys'] else 'X'} · RAG 핵심어 {'O' if rows[-1]['rag']['has_keys'] else 'X'}"
              f" · 근거 {len(rag['cited'])}건", flush=True)

    out = ROOT / "docs" / "rag_compare_results.json"
    out.write_text(json.dumps({"date": date.today().isoformat(), "model": llm.settings.chat_model, "cases": rows},
                              ensure_ascii=False, indent=1))
    print(f"저장: {out.relative_to(ROOT)} — RAG 없이 {sum(r['no_rag']['has_keys'] for r in rows)}/{len(rows)}, "
          f"RAG {sum(r['rag']['has_keys'] for r in rows)}/{len(rows)}")


if __name__ == "__main__":
    main()
