"""서비스 기능 영역 — 화면(Streamlit · 웹)이 함께 쓰는 진입점. (F2009 ~ F2011)

    status()          색인 건수 · 키 설정 여부 (F2012 안내용)
    answer()          문서 수집 → RAG 답변 (질의응답과 도메인 특화 기능이 같은 길을 쓴다)
    explore()         자연어 조건으로 항목 탐색 (F2011)
"""

import logging
import re
from collections.abc import Callable
from functools import lru_cache

from . import collector, domain, llm, prompts, rag, store
from .config import settings

log = logging.getLogger(__name__)


def status() -> dict:
    return {
        "domain": domain.DOMAIN,
        "service": domain.SERVICE_NAME,
        "key_ok": bool(settings.gms_key),
        "items_loaded": len(domain.load_items()),
        "meta_count": store.count(store.META),
        "doc_count": store.count(store.DOCS),
        "disclaimer": domain.DISCLAIMER,
        "notice": domain.NOTICE,
        "sample_questions": domain.SAMPLE_QUESTIONS,
        "features": {k: v["label"] for k, v in domain.FEATURES.items()},
        "top_k": settings.top_k,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
    }


def task_question(task: str, user_input: str) -> str:
    """특화 기능은 정해진 질문을 검색 · 답변 질문으로 쓴다. 질의응답은 사용자 입력 그대로."""
    feature = domain.FEATURES.get(task)
    return feature["question"] if feature else user_input


# 인사 · 감사 같은 짧은 말. 문서를 찾을 필요가 없으므로 수집 · 검색 없이 바로 답한다
SMALL_TALK = re.compile(
    r"(안녕|안뇽|하이|ㅎㅇ|hello|hi|hey|반가워|반갑|고마워|고맙|감사|ㄱㅅ|땡큐|thanks?|thank you|"
    r"잘\s*가|바이|bye|ㅂㅇ|ㅇㅋ|오케이|ok|좋아|굿)[\s!~.?ㅎㅋㅠ요습니다해용]*", re.I)


def small_talk(item_id: str, question: str) -> str | None:
    if not SMALL_TALK.fullmatch(question.strip()):
        return None
    name = domain.items_by_id()[item_id]["name"]
    if re.search(r"고마|고맙|감사|ㄱㅅ|땡큐|thank", question, re.I):
        return f"도움이 됐다니 다행이에요. {name}에 대해 더 궁금한 점이 있으면 물어보세요."
    return f"안녕하세요! {name}에 대해 궁금한 점을 물어보세요. 예: " + " / ".join(domain.SAMPLE_QUESTIONS[:2])


@lru_cache(maxsize=64)
def _standalone(item_id: str, question: str, history: tuple[tuple[str, str], ...]) -> str:
    item = domain.items_by_id()[item_id]
    turns = "\n".join(f"{'사용자' if role == 'user' else '답변'}: {rag.CITE_PATTERN.sub('', text)[:400]}"
                      for role, text in history)
    rewritten = llm.get_chat().invoke(prompts.standalone_question(domain.item_label(item), turns, question)).content
    return rewritten.strip().strip('"') or question


def standalone(item_id: str, question: str, history: list[dict] | None) -> str:
    """후속 질문("그럼 그 전 패치는?")을 이전 대화 없이도 뜻이 통하는 질문으로 바꾼다. 수집 · 검색에 이 질문을 쓴다.
    이전 대화가 없거나 바꾸기에 실패하면 원래 질문. (같은 질문으로 수집 · 답변이 두 번 불러도 LLM은 한 번만 부른다)"""
    recent = tuple((m["role"], m["content"]) for m in (history or [])[-settings.history_turns:]
                   if m.get("role") in ("user", "assistant") and m.get("content"))
    if not recent:
        return question
    try:
        return _standalone(item_id, question, recent)
    except Exception:
        log.exception("질문 바꿔 쓰기 실패 — 원래 질문으로 진행")
        return question


def collect(item_id: str, question: str, on_progress: Callable[[str], None] | None = None,
            task: str = "qa", history: list[dict] | None = None) -> dict:
    if task == "qa" and small_talk(item_id, question):
        return {"queries": [], "cached_queries": [], "kept": [], "dropped": [], "new_chunks": 0}
    item = domain.items_by_id()[item_id]
    question = standalone(item_id, question, history) if task == "qa" else question
    return collector.collect(item, question, on_progress, domain.feature_queries(task, item))


def answer(item_id: str, question: str, history: list[dict] | None = None, task: str = "qa") -> dict:
    if task == "qa" and (reply := small_talk(item_id, question)):
        return {"answer": reply, "sources": [], "cited": [], "question": question, "small_talk": True}
    asked = standalone(item_id, question, history) if task == "qa" else question
    result = rag.run(item_id, asked, history, task)
    if task == "patch":
        result["answer"] = domain.fix_patch_verdicts(result["answer"])
    # 질의응답에서 스킬을 물으면 그 스킬의 공식 영상을 함께 준다 ('궁극기는?' → R 영상)
    videos = domain.skill_videos(domain.items_by_id()[item_id], asked) if task == "qa" else []
    return {**result, "question": asked, "videos": videos}


EXPLORE_LIMIT = 24   # 필터만으로 찾은 결과를 화면에 보여 줄 최대 수


def explore(condition: str) -> dict:
    """자연어 조건으로 챔피언 찾기 (F2011).

    ① 조건 문장을 동의어 사전으로 필터(역할 · 포지션 · 종족 · 스킬 효과 · 난이도 · 이름 등)와 남은 말로 나눈다.
       (LLM에 맡기면 같은 문장도 실행마다 다르게 해석해서 규칙으로 한다 — domain.parse_condition)
    ② 필터는 코드가 173명 전체에 직접 적용한다 — 같은 조건이면 항상 같은 결과.
    ③ 남은 말(분위기 · 설정 같은 설명)이 있을 때만, 필터를 통과한 챔피언 안에서 의미 검색 → LLM이 고른다.
       LLM이 고른 결과도 필터로 다시 검사하고, 후보 밖 ID는 버린다.
    """
    filters, query, unsupported = domain.parse_condition(condition)
    applied = domain.describe_filter(filters)
    items = domain.load_items()
    pool = [i for i in items if domain.matches(i, filters)] if filters else items

    result = {"applied": applied, "unsupported": unsupported, "total": 0, "results": []}
    if not pool or (not filters and not query and unsupported):
        return result

    # 데이터에 없는 조건(성별 등)이 있으면 LLM 판단에 맡기지 않는다 — 반영할 수 있는 조건만 적용하고 화면에 알린다.
    if filters and (not query or unsupported):
        pool = sorted(pool, key=lambda i: i["name"])
        result["total"] = len(pool)
        result["results"] = [{**domain.item_card(i), "reason": f"조건({applied})에 해당합니다."} for i in pool[:EXPLORE_LIMIT]]
        return result

    ids = [i["id"] for i in pool]
    where = {"item_id": {"$in": ids}} if filters else None
    docs = store.search_items(query or condition, k=min(settings.explore_candidates, len(ids)), where=where)
    # 키워드 후보: 주제어(얼음 → 서리 · 빙결 …)가 정보에 많이 나오는 챔피언을 먼저 넣고, 의미 검색 후보를 뒤에 붙인다
    terms = domain.theme_terms(query or condition)
    scored = sorted(((sum(domain.item_text(i).count(t) for t in terms), i) for i in pool), key=lambda x: -x[0])
    keyword = [{"id": i["id"], "text": domain.item_text(i)} for n, i in scored[:settings.explore_candidates] if n > 0]
    seen_ids = {c["id"] for c in keyword}
    candidates = keyword + [{"id": d.metadata["item_id"], "text": d.page_content} for d in docs
                            if d.metadata["item_id"] not in seen_ids]
    picked = llm.parse_json(llm.ask(prompts.explore_selection(condition, candidates, applied)))
    allowed, by_id, seen = {c["id"] for c in candidates}, domain.items_by_id(), set()
    for row in picked if isinstance(picked, list) else []:
        if not isinstance(row, dict):
            continue
        item_id = str(row.get("id", "")).strip("<> ")
        if item_id in allowed and item_id not in seen and domain.matches(by_id[item_id], filters):
            seen.add(item_id)
            result["results"].append({**domain.item_card(by_id[item_id]), "reason": str(row.get("reason", ""))})
    result["total"] = len(result["results"])
    return result
