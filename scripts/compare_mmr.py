"""F2014 — 유사도 검색과 MMR 검색의 근거 목록 비교. 같은 질문에 두 방식을 각각 적용한다.

    python scripts/compare_mmr.py        # → docs/mmr_compare_results.json (비교 문서 docs/MMR_비교.md 의 원자료)

비교 지표 (외부 문서 근거 TOP_K개 기준)
    서로 다른 문서 수     많을수록 근거가 여러 문서에 퍼져 있다
    이어진 청크 쌍        같은 문서의 n번 · n+1번 청크가 함께 뽑힌 수. 청크는 200자씩 겹치므로 내용 중복이다
    근거끼리 유사도       근거 청크 임베딩끼리의 평균 코사인 유사도. 높을수록 서로 비슷한 내용이 몰려 있다
    질문 관련도          질문과 근거 청크의 평균 코사인 유사도. 다양성을 얻느라 관련도를 얼마나 잃었는지 본다
"""

import itertools
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ragapp import features, llm, store  # noqa: E402
from ragapp.config import settings  # noqa: E402

CASES = [
    ("Jinx", "징크스의 과거와 자운에서 겪은 일을 알려줘"),
    ("Ahri", "아리의 배경 이야기와 출신 지역 아이오니아는 어떤 곳이야?"),
    ("Yasuo", "야스오의 스토리를 알려줘"),
    ("Garen", "가렌은 최근 패치에서 어떻게 바뀌었고 데마시아에서 어떤 위치야?"),
    ("LeeSin", "리 신은 최근 패치들에서 어떻게 바뀌었어?"),
]


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def describe(docs, query_vec, embed) -> dict:
    vecs = [np.array(v) for v in embed.embed_documents([d.page_content for d in docs])]
    keys = [(d.metadata["doc_id"], d.metadata["chunk"]) for d in docs]
    adjacent = sum(1 for (d1, c1), (d2, c2) in itertools.combinations(keys, 2) if d1 == d2 and abs(c1 - c2) == 1)
    pairs = list(itertools.combinations(vecs, 2))
    return {
        "evidence": [f"({d.metadata['source_kind']}) {d.metadata['title']} #{d.metadata['chunk']}" for d in docs],
        "distinct_docs": len({k[0] for k in keys}),
        "adjacent_pairs": adjacent,
        "redundancy": round(sum(cosine(a, b) for a, b in pairs) / max(len(pairs), 1), 3),
        "relevance": round(sum(cosine(query_vec, v) for v in vecs) / max(len(vecs), 1), 3),
    }


def main() -> None:
    embed = llm.get_embeddings()
    rows = []
    for item_id, question in CASES:
        features.collect(item_id, question)   # 비교 전에 필요한 문서를 모아 둔다 (이미 있으면 건너뜀)
        query_vec = np.array(embed.embed_query(question))
        row = {"item_id": item_id, "question": question}
        for mode in ("similarity", "mmr"):
            docs = store.search_documents(item_id, question, k=settings.top_k, search_type=mode)
            row[mode] = describe(docs, query_vec, embed)
        rows.append(row)
        s, m = row["similarity"], row["mmr"]
        print(f"· {question}\n    문서 수 {s['distinct_docs']} → {m['distinct_docs']} · 이어진 청크 {s['adjacent_pairs']} → {m['adjacent_pairs']}"
              f" · 근거끼리 유사도 {s['redundancy']} → {m['redundancy']} · 질문 관련도 {s['relevance']} → {m['relevance']}", flush=True)
    out = ROOT / "docs" / "mmr_compare_results.json"
    out.write_text(json.dumps({"date": date.today().isoformat(), "top_k": settings.top_k, "fetch_k": settings.fetch_k,
                               "lambda": settings.mmr_lambda, "cases": rows}, ensure_ascii=False, indent=1))
    print(f"저장: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
