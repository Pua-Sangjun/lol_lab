"""RAG 파이프라인 — LangGraph retrieve → generate 두 노드. (F2006 ~ F2008)

    retrieve  선택한 항목의 메타데이터 청크(검색 없이 항상) + 외부 문서 청크(item_id로 범위를 좁혀 Top-k)
              → 병합 · 중복 제거 → [근거 N] 번호 부여
    generate  프롬프트 3으로 근거만 사용해 답한다. 근거마다 출처 유형(챔피언 정보 · 유니버스 · 패치 노트 · 위키백과)을 붙인다.
"""

import re
from functools import lru_cache
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import domain, llm, prompts, store
from .config import settings

# [근거 3], [근거 3, 5], [근거 1, 근거 2] 처럼 LLM이 쓰는 변형을 모두 받는다.
CITE_PATTERN = re.compile(r"\[근거([^\]]*)\]")
PATCH_QUESTION = re.compile(r"패치|상향|하향|버프|너프|바뀌|바꼈|변경|조정")
NUMBER_QUESTION = re.compile(r"피해|수치|얼마|몇|재사용|대기\s*시간|쿨|마나|체력|공격력|방어력|마법\s*저항|능력치|스탯|계수|사거리|이동\s*속도")
PATCH_LIMIT = 5   # 패치 질문에 먼저 넣는 챔피언 패치 노트 수 (대부분 1청크)


class RAGState(TypedDict, total=False):
    item_id: str
    question: str
    history: list[dict]       # 이전 대화 [{"role", "content"}]
    task: str                 # "qa" | domain.FEATURES 의 키 ("patch" · "story")
    sources: list[dict]       # 번호가 붙은 근거
    answer: str


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def retrieve(state: RAGState) -> RAGState:
    item_id, question = state["item_id"], state["question"]
    sources, seen_ids, seen_texts = [], set(), set()

    def add(chunk_id: str, text: str, meta: dict) -> None:
        key = _normalize(text)
        if chunk_id in seen_ids or key in seen_texts:
            return  # 두 컬렉션 · 여러 검색 결과에서 겹친 청크는 하나만 남긴다
        seen_ids.add(chunk_id)
        seen_texts.add(key)
        sources.append({
            "number": len(sources) + 1,
            "chunk_id": chunk_id,
            "kind": meta["source_kind"],
            "kind_label": domain.SOURCE_KINDS[meta["source_kind"]],
            "title": meta["title"],
            "url": meta["url"],
            "text": text,
        })

    meta_chunk = store.get_item_chunk(item_id)
    if meta_chunk:
        add(item_id, meta_chunk.page_content, meta_chunk.metadata)
    docs = store.search_documents(item_id, question, k=settings.top_k)
    version_of = lambda d: domain.patch_order(re.sub(r"[^\d.]", "", d.metadata["title"].split(" ")[0]))
    # 패치 · 수치 · 스킬을 묻는 질문이면 이 챔피언의 패치 노트를 최신순으로 먼저 넣는다(최대 PATCH_LIMIT편).
    # 지금의 스킬 수치는 패치 노트에만 있다(챔피언 정보의 스킬 설명에는 수치가 없다).
    # - 주제가 섞인 질문('아케인에서 어떤 인물이고 최근 패치에서는?')은 의미 검색 상위를 다른 문서가 차지해 최신 패치가 밀려났다.
    # - MMR은 형식이 비슷한 패치 노트끼리를 '겹친다'고 보고 일부를 빼곤 했다
    #   ('최근 패치들'에서 26.10이 빠짐, '가렌 궁극기 고정 피해량'에서 정답이 든 26.14가 빠짐). 모두 실측.
    item = domain.items_by_id()[item_id]
    if PATCH_QUESTION.search(question) or NUMBER_QUESTION.search(question) or domain.asked_skills(item, question):
        name = item["name"]   # 함께 모은 아이템 패치 노트('… — 로켓 벨트')는 빼고 챔피언 자신의 것만
        own_patches = [d for d in store.get_documents(item_id, "patch") if d.metadata["title"].endswith(f"— {name}")]
        newest_first = sorted(own_patches, key=lambda d: (version_of(d), -d.metadata["chunk"]), reverse=True)
        docs = newest_first[:PATCH_LIMIT] + docs
    # 패치 노트는 최신 버전이 앞에 오게 한다. 순서가 섞이면 LLM이 앞에 온 옛 패치를 '최근'으로 착각한다.
    patches = sorted((d for d in docs if d.metadata["source_kind"] == "patch"), key=version_of, reverse=True)
    others = [d for d in docs if d.metadata["source_kind"] != "patch"]
    for doc in patches + others:
        m = doc.metadata
        add(f"{m['item_id']}:{m['doc_id']}:{m['chunk']}", doc.page_content, m)
    # 아이템 · 룬: 질문에 이름이 나온 것만 넣는다(이름 정확 매칭, domain.find_refs).
    for ref in domain.find_refs(question, settings.ref_k):
        add(ref["id"], ref["text"], {"source_kind": ref["kind"], "title": ref["title"], "url": ref["url"]})
    return {"sources": sources}


def _history_messages(history: list[dict]) -> list[dict]:
    """이전 대화는 최근 N개만, 이전 답변의 근거 번호는 지워서 넘긴다(이번 근거 번호와 섞이지 않게)."""
    recent = history[-settings.history_turns:] if settings.history_turns else []
    return [
        {"role": m["role"], "content": CITE_PATTERN.sub("", m["content"])}
        for m in recent if m.get("role") in ("user", "assistant")
    ]


def generate(state: RAGState) -> RAGState:
    sources = state.get("sources", [])
    if not sources:
        return {"answer": f"{prompts.NOT_FOUND}. (검색된 근거가 없습니다)"}
    item = domain.items_by_id()[state["item_id"]]
    context = "\n\n".join(
        f"[근거 {s['number']}] ({s['kind_label']}) {s['title']}\n{s['text']}" for s in sources
    )
    feature = domain.FEATURES.get(state.get("task", "qa"))
    prompt = prompts.answer_generation(
        context, domain.item_label(item), state["question"],
        feature["instruction"] if feature else "", note=f"{domain.answer_note()}\n- {domain.OUT_OF_SCOPE}",
    )
    messages = _history_messages(state.get("history", [])) + [{"role": "user", "content": prompt}]
    return {"answer": llm.get_chat().invoke(messages).content}


@lru_cache(maxsize=1)
def graph():
    builder = StateGraph(RAGState)
    builder.add_node("retrieve", retrieve)
    builder.add_node("generate", generate)
    builder.add_edge(START, "retrieve")
    builder.add_edge("retrieve", "generate")
    builder.add_edge("generate", END)
    return builder.compile()


def cited_numbers(answer: str) -> set[int]:
    return {int(n) for group in CITE_PATTERN.findall(answer) for n in re.findall(r"\d+", group)}


def cited_sources(answer: str, sources: list[dict]) -> list[dict]:
    """답변이 실제로 인용한 근거만 남긴다. 인용이 없으면 빈 목록. (F2008)"""
    numbers = cited_numbers(answer)
    # 같은 문서의 여러 부분(청크)을 인용하면 한 줄로 합친다 — 번호는 '5·6'처럼 함께 보인다(label)
    merged: dict[tuple, dict] = {}
    for s in sources:
        if s["number"] not in numbers:
            continue
        key = (s["title"], s["url"])
        if key in merged:
            merged[key]["label"] += f"·{s['number']}"
        else:
            merged[key] = {**s, "label": str(s["number"])}
    return list(merged.values())


def run(item_id: str, question: str, history: list[dict] | None = None, task: str = "qa") -> dict:
    state = graph().invoke(
        {"item_id": item_id, "question": question, "history": history or [], "task": task}
    )
    return {
        "answer": state["answer"],
        "sources": state["sources"],
        "cited": cited_sources(state["answer"], state["sources"]),
    }
