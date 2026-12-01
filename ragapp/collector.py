"""외부 문서 수집 — 검색어 추출(프롬프트 1) → 출처별 검색 → 후보 선별(프롬프트 2) → 본문 수집 → 색인. (F2003 ~ F2005)

출처 세 가지 (ragapp/sources/)
    universe  LoL 유니버스 — 배경 이야기 · 지역
    patch     패치 노트 — 이 챔피언 구역만
    wiki      한국어 위키백과 — 게임 밖 배경

수집 캐시 (NF2002)
    data/collect_cache.json 에 챔피언별로 수집한 (출처, 검색어)와 문서를 기록한다.
    이미 수집한 검색어는 다시 검색하지 않고, 이미 색인한 문서는 다시 받지 않는다.
"""

import json
import logging
import threading
from collections.abc import Callable
from datetime import date

from . import domain, llm, prompts, store
from .config import settings
from .sources import patchnotes, universe, wikipedia

log = logging.getLogger(__name__)

CACHE_PATH = settings.data_dir / "collect_cache.json"
MIN_WIKI_LENGTH = 300  # 이보다 짧은 위키백과 문서는 근거로 쓸 내용이 없어 버린다 (패치 노트 구역은 원래 짧아 예외)
_lock = threading.Lock()


def _search(source: str, item: dict, query: str) -> list[dict]:
    limit = settings.candidates_per_query
    if source == "universe":
        return universe.search(query, limit)
    if source == "patch":
        return patchnotes.search(item["slug"], item["name"], query, limit)
    if source == "wiki":
        return wikipedia.search(query, limit)
    return []


def _fetch(source: str, candidate: dict) -> dict | None:
    if source == "universe":
        return universe.fetch(candidate["doc_id"])
    if source == "patch":
        return patchnotes.fetch(candidate["doc_id"])
    if source == "wiki":
        return wikipedia.fetch(candidate["title"])
    return None


def _load_cache() -> dict:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text())
    return {}


def _save_cache(cache: dict) -> None:
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1))


def extract_queries(item: dict, question: str) -> list[dict]:
    """프롬프트 1. [{"source", "query"}]. 파싱에 실패하면 빈 목록(챔피언 자체 문서만으로 진행)."""
    raw = llm.ask(prompts.query_extraction(domain.item_label(item), question, settings.max_queries))
    parsed = llm.parse_json(raw)
    if not isinstance(parsed, list):
        log.warning("검색어 추출 결과를 해석하지 못했습니다: %r", raw[:200])
        return []
    queries, seen = [], set()
    for row in parsed:
        if not isinstance(row, dict):
            continue
        source, query = str(row.get("source", "")).strip(), str(row.get("query", "")).strip()
        if source in ("universe", "patch", "wiki") and query and (source, query) not in seen:
            seen.add((source, query))
            queries.append({"source": source, "query": query})
    return queries[: settings.max_queries]


def select_candidates(item: dict, question: str, candidates: list[dict]) -> list[dict]:
    """프롬프트 2. 출처 · 제목 · 요약만 보여 주고 색인할 문서를 고르게 한다."""
    if not candidates:
        return []
    raw = llm.ask(prompts.candidate_selection(domain.item_label(item), question, candidates))
    parsed = llm.parse_json(raw)
    if not isinstance(parsed, list):
        log.warning("후보 선별 결과를 해석하지 못했습니다: %r", raw[:200])
        return []
    picked = {int(n) for n in parsed if str(n).isdigit()}
    return [c for n, c in enumerate(candidates, start=1) if n in picked]


def _label(q: dict) -> str:
    return f"{domain.SOURCE_KINDS[q['source']]}: {q['query']}"


def _cache_key(q: dict) -> str:
    """패치 노트 검색은 최신 패치 버전을 키에 넣는다. 새 패치가 나오면 '최근 패치'를 다시 찾아야 하기 때문이다."""
    if q["source"] == "patch":
        versions = [p["version"] for p in patchnotes.patch_index()]
        latest = max(versions, key=domain.patch_order) if versions else ""
        return f"patch:{q['query']}@{latest}"
    return f"{q['source']}:{q['query']}"


def is_own_patch(item: dict, candidate: dict) -> bool:
    """이 챔피언 자신의 패치 노트 후보인지 (아이템 패치 노트가 아니라). patchnotes.search 제목: '26.21 패치 노트 — 징크스'"""
    return candidate["source"] == "patch" and candidate["title"].endswith(f"— {item['name']}")


def collect(item: dict, question: str, on_progress: Callable[[str], None] | None = None,
            extra_queries: list[dict] | None = None) -> dict:
    """질문에 필요한 외부 문서를 모아 색인한다. 화면에 보여 줄 수집 결과를 돌려준다.

    extra_queries: 특화 기능이 꼭 찾아야 하는 (출처, 검색어). 프롬프트 1 결과 앞에 붙인다.
    """
    progress = on_progress or (lambda message: None)
    with _lock:
        cache = _load_cache()
    entry = cache.setdefault(item["id"], {"queries": {}, "docs": {}})
    result = {"queries": [], "cached_queries": [], "kept": [], "dropped": [], "new_chunks": 0}

    def index(page: dict, source: str, query: str) -> None:
        result["new_chunks"] += store.index_document(item, page, query=query, source_kind=source)
        entry["docs"][page["doc_id"]] = page["title"]
        result["kept"].append(page["title"])

    # ① 챔피언 자체 문서(유니버스 배경 이야기) — 선별 · 길이 규칙보다 우선해 항상 색인한다.
    self_id = domain.self_document_id(item)
    if item.get("universe_slug") and self_id not in entry["docs"]:
        progress(f"{item['name']}의 배경 이야기를 받는 중")
        page = universe.fetch(self_id)
        if page:
            index(page, "universe", item["name"])

    # ② 프롬프트 1 — 어느 출처에서 무엇을 찾을지. 이미 수집한 검색어는 건너뛴다.
    progress("어떤 문서가 필요한지 정하는 중")
    queries = list(extra_queries or [])
    # 같은 질문이면 지난번 프롬프트 1 결과를 그대로 쓴다 — LLM은 같은 질문에도 검색어를 조금씩 다르게 뽑아,
    # 이미 찾은 검색어인데도 문자열이 달라 다시 검색하곤 했다(실측). LLM 호출도 한 번 준다. (NF2002)
    asked = entry.setdefault("questions", {})
    extracted = asked.get(question)
    if extracted is None:
        extracted = extract_queries(item, question)
        asked[question] = extracted
    queries += [q for q in extracted if q not in queries]
    result["queries"] = [_label(q) for q in queries]
    new_queries = [q for q in queries if _cache_key(q) not in entry["queries"]]
    result["cached_queries"] = [_label(q) for q in queries if q not in new_queries]

    # ③ 출처별 검색 → 후보 (이미 색인한 문서 · 중복 후보는 뺀다)
    candidates, seen = [], set(entry["docs"]) | {self_id}
    for q in new_queries:
        progress(f"{_label(q)} 검색 중")
        for found in _search(q["source"], item, q["query"]):
            if found["doc_id"] not in seen:
                seen.add(found["doc_id"])
                candidates.append({**found, "source": q["source"], "query": q["query"],
                                   "source_label": domain.SOURCE_KINDS[q["source"]]})

    # 이 챔피언 자신의 패치 노트는 배경 이야기처럼 선별 없이 색인한다.
    # LLM이 '최근이 아니다'며 버리면 검색어는 수집 완료로 남아 다시는 모이지 않았다(실측: 아리 26.6).
    own = [c for c in candidates if is_own_patch(item, c)]
    for candidate in own:
        progress(f"'{candidate['title']}' 받는 중")
        page = _fetch(candidate["source"], candidate)
        if page:
            index(page, candidate["source"], candidate["query"])
    candidates = [c for c in candidates if c not in own]

    # ④ 프롬프트 2 — 후보 선별, ⑤ 본문 수집 · 색인
    if candidates:
        progress(f"후보 문서 {len(candidates)}건 중 근거로 쓸 문서를 고르는 중")
        selected = select_candidates(item, question, candidates)
        selected_ids = {c["doc_id"] for c in selected}
        result["dropped"] = [c["title"] for c in candidates if c["doc_id"] not in selected_ids]
        for candidate in selected:
            progress(f"'{candidate['title']}' 받는 중")
            page = _fetch(candidate["source"], candidate)
            if not page or (candidate["source"] == "wiki" and len(page["text"]) < MIN_WIKI_LENGTH):
                result["dropped"].append(candidate["title"])
                continue
            index(page, candidate["source"], candidate["query"])

    today = date.today().isoformat()
    for q in new_queries:
        entry["queries"][_cache_key(q)] = today
    with _lock:
        latest = _load_cache()
        latest[item["id"]] = entry
        _save_cache(latest)
    return result


def prefetch(item: dict) -> dict:
    """자주 쓰는 문서를 LLM 없이 미리 모은다 (scripts/prefetch_docs.py). 처음 묻는 질문이 문서 수집을 기다리지 않게 한다.

        배경 이야기(항상 쓰는 챔피언 자체 문서) · 최근 패치 노트(이 챔피언이 바뀐 패치) · 출신 지역 문서
    collect()와 같은 캐시에 '이미 찾은 검색어'로 적어 두므로, 같은 검색어가 나오면 수집 단계를 건너뛴다.
    """
    with _lock:
        cache = _load_cache()
    entry = cache.setdefault(item["id"], {"queries": {}, "docs": {}})
    result = {"new_chunks": 0, "kept": []}

    def index(page: dict, source: str, query: str) -> None:
        result["new_chunks"] += store.index_document(item, page, query=query, source_kind=source)
        entry["docs"][page["doc_id"]] = page["title"]
        result["kept"].append(page["title"])

    self_id = domain.self_document_id(item)
    if item.get("universe_slug") and self_id not in entry["docs"]:
        page = universe.fetch(self_id)
        if page:
            index(page, "universe", item["name"])

    queries = [{"source": "patch", "query": "최근 패치"}]
    if item["region"] != "무소속":
        queries.append({"source": "universe", "query": item["region"]})
    for q in queries:
        own_patches = q["source"] == "patch"   # 자신의 패치 노트는 이미 찾은 검색어여도 빠진 것을 채운다
        if _cache_key(q) in entry["queries"] and not own_patches:
            continue
        for found in _search(q["source"], item, q["query"]):
            if found["doc_id"] in entry["docs"]:
                continue
            if q["source"] == "universe" and not found["doc_id"].startswith("universe-faction-"):
                continue   # 지역 이름으로 찾은 것 중 지역 문서만
            if own_patches and not is_own_patch(item, {**found, "source": "patch"}):
                continue
            page = _fetch(q["source"], {**found, "source": q["source"]})
            if page:
                index(page, q["source"], q["query"])
        entry["queries"][_cache_key(q)] = date.today().isoformat()

    with _lock:
        latest = _load_cache()
        latest[item["id"]] = entry
        _save_cache(latest)
    return result
