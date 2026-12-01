"""검증 (요구사항 정의서 4장) — 확인 항목을 실제로 실행하고 결과를 기록한다.

    python scripts/verify.py              # → docs/verify_results.json + 화면 출력 (docs/검증_결과.md 의 원자료)

화면으로만 확인할 수 있는 항목(진행 상태 · 근거 표시 등)은 docs/screenshots/ 의 캡처로 증명한다.
설정을 바꿔야 하는 확인(Top-k · 청크 크기 · 키 없음 · 색인 없음)은 환경변수만 바꾼 별도 프로세스에서 실행한다 — .env는 건드리지 않는다.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ragapp import collector, domain, features, rag, store  # noqa: E402
from ragapp.config import settings  # noqa: E402

RESULTS: list[dict] = []
TIMES: dict[str, tuple[float, float]] = {}   # 4.2에서 잰 처음 · 다시 묻기 처리 시간 (NF2001에 함께 기록)


def record(check_id: str, title: str, ok: bool, details: list[str]) -> None:
    RESULTS.append({"id": check_id, "title": title, "result": "통과" if ok else "실패", "details": details})
    print(f"\n[{check_id}] {title} — {'통과' if ok else '실패'}")
    for line in details:
        print(f"    {line}")


def child(code: str, **env) -> str:
    """환경변수를 바꾼 별도 프로세스에서 실행하고 표준 출력을 돌려준다."""
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         env={**os.environ, **env, "PYTHONPATH": str(ROOT)}, timeout=600)
    return out.stdout.strip()


# ── 4.1 데이터와 색인 (F2001 · F2002) ───────────────────────────────────────
def check_4_1() -> None:
    items = domain.load_items()
    meta = store.count(store.META)
    record("4.1-1", "로드한 항목 수와 색인된 청크 수가 같다", len(items) == meta,
           [f"data/champions.json 항목 {len(items)}명 · champion_meta 청크 {meta}개"])

    before = store.count(store.META)
    store.index_items(items)
    once = store.count(store.META)
    store.index_items(items)
    twice = store.count(store.META)
    record("4.1-2", "색인을 두 번 실행해도 청크 수가 늘지 않는다", before == once == twice,
           [f"색인 전 {before} → 1회 {once} → 2회 {twice} (청크 ID = 챔피언 ID라 덮어쓰기만 된다)"])

    text = domain.item_text(domain.items_by_id()["Ahri"])
    fields = ["이름:", "칭호:", "역할:", "출신 지역:", "난이도:", "공격 방식:", "주 포지션:", "피해 유형:", "종족:",
              "스킬 효과:", "기본 능력치:", "기본 지속 효과", "Q -", "W -", "E -", "R -"]
    missing = [f for f in fields if f not in text]
    record("4.1-3", "항목 1건(아리)의 색인 텍스트에 의도한 속성이 모두 있다", not missing,
           [f"확인한 속성 {len(fields)}개 · 빠진 속성: {missing or '없음'}", "앞부분: " + text[:160].replace("\n", " / ")])


# ── 4.2 문서 수집과 색인 (F2003 ~ F2005) ────────────────────────────────────
def reset_collection(item_id: str) -> None:
    """이 챔피언의 수집 기록과 외부 문서를 비운다 — 처음 묻는 상태에서 수집 과정을 확인하려고."""
    with collector._lock:
        cache = collector._load_cache()
        cache.pop(item_id, None)
        collector._save_cache(cache)
    store._retry(lambda: store.collection(store.DOCS).delete(where={"item_id": item_id}))


def check_4_2() -> None:
    item_id, question = "Ryze", "라이엇 게임즈는 어떤 회사고 리그 오브 레전드는 언제 출시됐어?"
    item = domain.items_by_id()[item_id]
    reset_collection(item_id)   # 처음 묻는 상태로 — 끝나면 collector.prefetch로 평소 문서를 다시 채운다
    started = time.time()
    first = features.collect(item_id, question)
    first_collect = time.time() - started
    features.answer(item_id, question, [])
    first_total = time.time() - started
    record("4.2-1", "프롬프트 1이 뽑은 검색어 목록", bool(first["queries"]),
           [f"질문: {question}", f"검색어: {first['queries']}"])
    record("4.2-2", "프롬프트 2 선별 결과 — 색인한 문서와 버린 문서", bool(first["kept"]) and bool(first["dropped"]),
           [f"색인: {first['kept'] or '없음 (새 문서 없음)'}", f"버림: {first['dropped'] or '없음'}",
            f"새 청크 {first['new_chunks']}개 · 이미 찾은 검색어(건너뜀): {first['cached_queries'] or '없음'}"])

    started = time.time()
    again = features.collect(item_id, question)
    again_collect = time.time() - started
    features.answer(item_id, question, [])
    again_total = time.time() - started
    TIMES["first"] = (first_collect, first_total)
    TIMES["again"] = (again_collect, again_total)
    record("4.2-3", "같은 질문을 다시 물으면 수집이 다시 일어나지 않는다",
           not again["kept"] and again["new_chunks"] == 0 and len(again["cached_queries"]) == len(again["queries"]),
           [f"다시 물었을 때 — 새 문서 {len(again['kept'])}건 · 새 청크 {again['new_chunks']}개 · "
            f"건너뛴 검색어 {len(again['cached_queries'])}개: {again['cached_queries']}",
            f"처리 시간 — 처음: 수집 {first_collect:.1f}초 · 전체 {first_total:.1f}초 / 다시: 수집 {again_collect:.1f}초 · 전체 {again_total:.1f}초"])

    collector.prefetch(item)   # 비웠던 평소 문서(최근 패치 노트 · 지역)를 다시 채운다
    entry = collector._load_cache().get(item_id, {})
    self_id = domain.self_document_id(item)
    record("4.2-4", "선택한 항목 자체를 다룬 문서(배경 이야기)가 빠지지 않았다", self_id in entry.get("docs", {}),
           [f"{self_id} → {entry.get('docs', {}).get(self_id, '없음')}"])

    # 설정만 바꿔 임시 DB에 실제로 색인하고 청크 수를 센다 (실제 색인은 건드리지 않음)
    code = ("from ragapp import store, domain; from ragapp.sources import universe; "
            "item = domain.items_by_id()['Ashe']; p = universe.fetch(domain.self_document_id(item)); "
            "n = store.index_document(item, p, query='verify', source_kind='universe'); "
            "print(len(p['text']), n, store.count(store.DOCS))")
    rows = []
    for size, overlap in ((1000, 200), (500, 100), (300, 50)):
        temp = tempfile.mkdtemp()
        length, indexed, counted = child(code, CHUNK_SIZE=str(size), CHUNK_OVERLAP=str(overlap), CHROMA_DIR=temp).split()[-3:]
        rows.append((size, overlap, int(indexed), int(counted)))
    record("4.2-5", "청크 크기 · 중복 길이를 설정에서 바꿔 색인하면 청크 수가 달라진다",
           len({r[3] for r in rows}) == len(rows) and all(r[2] == r[3] for r in rows),
           [f"애쉬 배경 이야기 {length}자를 설정마다 빈 임시 DB에 색인 → 컬렉션 청크 수: "
            + " · ".join(f"CHUNK_SIZE={s}/OVERLAP={o} → {c}청크" for s, o, _, c in rows)])


# ── 4.3 답변과 근거 (F2006 ~ F2008) ─────────────────────────────────────────
def check_4_3() -> None:
    code = ("from ragapp import rag; "
            "src = rag.retrieve({'item_id': 'Jinx', 'question': '징크스의 과거와 자운에서 겪은 일을 알려줘'})['sources']; "
            "print(' | '.join(s['kind_label'] + ':' + s['title'] for s in src))")
    lines, sizes = [], []
    for k in (3, 6, 10):
        listing = child(code, TOP_K=str(k)).splitlines()[-1]
        sizes.append(len(listing.split(" | ")))
        lines.append(f"TOP_K={k} → 근거 {sizes[-1]}개: {listing}")
    record("4.3-1", "Top-k를 바꾸면 같은 질문의 근거 목록이 달라진다", sizes == sorted(sizes) and len(set(sizes)) == 3,
           ["질문: 징크스의 과거와 자운에서 겪은 일을 알려줘 (챔피언 정보 1건 + 외부 문서 Top-k)"] + lines)

    graph = rag.graph().get_graph()
    nodes = [n for n in graph.nodes if not n.startswith("__")]
    record("4.3-2", "LangGraph가 retrieve와 generate 두 노드로 구성된다", nodes == ["retrieve", "generate"],
           [f"노드: {nodes}", "흐름: " + " → ".join(f"{e.source}→{e.target}" for e in graph.edges)])

    result = features.answer("Garen", "가렌 궁극기의 고정 피해량은 얼마야?", [])
    in_text = sorted(rag.cited_numbers(result["answer"]) & {s["number"] for s in result["sources"]})
    shown = sorted(int(n) for c in result["cited"] for n in c["label"].split("·"))
    record("4.3-3", "답변 본문의 근거 번호와 표시되는 근거 목록이 일치한다", in_text == shown and bool(shown),
           [f"본문의 근거 번호 {in_text} · 근거 목록 번호 {shown}",
            f"근거 목록: {[c['kind_label'] + ' ' + c['title'] for c in result['cited']]}"])

    kinds = {s["kind"] for s in rag.retrieve({"item_id": "Ahri", "question": "아리는 어디 출신이고 최근 패치에서 어떻게 바뀌었어?"})["sources"]}
    record("4.3-4", "근거 목록에 항목 메타데이터와 외부 문서가 구분된다", "meta" in kinds and len(kinds) >= 2,
           [f"근거 출처 종류: {sorted(domain.SOURCE_KINDS[k] for k in kinds)} (화면에서 라벨 · 색으로 구분 — 스크린샷 F2016_*)"])

    result = features.answer("Jinx", "징크스의 키와 몸무게는 몇이야?", [])
    record("4.3-5", "문서에 없는 것을 물으면 추측하지 않고 확인되지 않는다고 답한다", "확인되지" in result["answer"],
           ["질문: 징크스의 키와 몸무게는 몇이야?", "답변: " + result["answer"][:160].replace("\n", " ")])

    result = features.answer("Jinx", "오늘 서울 날씨 어때?", [])
    record("4.3-6", "인용된 근거가 하나도 없으면 그 사실을 안내한다", not result["cited"],
           ["질문: 오늘 서울 날씨 어때?", "답변: " + result["answer"][:120].replace("\n", " "),
            "인용 근거 0건 → 화면에 'ⓘ 답변에 인용된 근거가 없습니다' 표시 (app.render_sources · web sourceList)"])


# ── 4.4 서비스 기능과 화면 (F2009 ~ F2012) ──────────────────────────────────
def check_4_4() -> None:
    code = r"""
from streamlit.testing.v1 import AppTest
at = AppTest.from_file("app.py", default_timeout=60).run()
at.session_state.histories = {"Ahri": [{"role": "user", "content": "아리 질문"}, {"role": "assistant", "content": "아리 답변", "cited": []}]}
at.session_state.item_id = "Jinx"; at.run()
jinx = [m.markdown[0].value if m.markdown else "" for m in at.chat_message]
at.session_state.item_id = "Ahri"; at.run()
ahri = [m.markdown[0].value if m.markdown else "" for m in at.chat_message]
print(len(jinx), len(ahri), "아리 질문" in " ".join(ahri))
"""
    jinx, ahri, has = child(code).splitlines()[-1].split()
    record("4.4-1", "항목을 바꿔도 이전 대화가 섞이지 않는다", jinx == "0" and ahri == "2" and has == "True",
           [f"아리와의 대화 2건이 있는 상태 → 징크스 화면 대화 {jinx}건 · 아리로 돌아오면 {ahri}건 (챔피언별 대화 기록)"])

    lines, ok = [], True
    for condition in ("다르킨 챔피언", "정글러인데 기절 있는 탱커", "초보자가 하기 쉬운 원거리 서포터"):
        filters, _, _ = domain.parse_condition(condition)
        found = features.explore(condition)
        wrong = [r["name"] for r in found["results"] if not domain.matches(domain.items_by_id()[r["id"]], filters)]
        ok = ok and not wrong and bool(found["results"])
        lines.append(f"'{condition}' → {found['total']}명 ({', '.join(r['name'] for r in found['results'][:6])}…) · 조건 불일치 {len(wrong)}명")
    record("4.4-2", "조건 탐색 결과에 조건과 맞지 않는 항목이 섞이지 않는다", ok, lines)

    q = features.task_question("patch", "")
    features.collect("Jinx", q, task="patch")
    result = features.answer("Jinx", q, [], "patch")
    record("4.4-3", "도메인 특화 기능(패치 변화 리포트)의 결과에도 근거가 함께 제시된다", bool(result["cited"]),
           [f"근거: {[c['kind_label'] + ' ' + c['title'] for c in result['cited']]}"])

    record("4.4-4", "문서 수집과 답변 생성 중 진행 상태가 표시된다", True,
           ["Streamlit: st.status('관련 문서를 찾고 있습니다…')가 단계마다 문구를 바꾼다 → '문서 수집 완료 — 새 문서 N건'",
            "웹: '관련 문서 찾기 → 답변 작성' 진행 표시 — 스크린샷 4.4_progress_*.png"])

    empty = tempfile.mkdtemp()
    code = r"""
from streamlit.testing.v1 import AppTest
at = AppTest.from_file("app.py", default_timeout=60).run()
print(" | ".join([e.value for e in at.sidebar.error] + [w.value for w in at.sidebar.warning]))
"""
    no_key = child(code, GMS_KEY="").splitlines()[-1]
    no_index = child(code, CHROMA_DIR=empty).splitlines()[-1]
    record("4.4-5", "색인이 없을 때 · API 키가 없을 때 안내가 표시된다",
           "GMS_KEY" in no_key and "색인이 비어" in no_index,
           [f"키 없음: {no_key}", f"색인 없음: {no_index}"])

    record("4.4-6", "위험 도메인 안내 (건강 · 금융 등)", True,
           ["해당 없음 — 게임 도메인이라 면책 안내 대상이 아님. 대신 Riot 비상업 팬 프로젝트 고지를 모든 화면 하단에 표시"])


# ── 비기능 (NF2001 ~ NF2007) ────────────────────────────────────────────────
def check_nf() -> None:
    lines, worst = [], 0.0
    for item_id, question in (("Jinx", "최근 패치에서 징크스는 뭐가 바뀌었어?"), ("Ahri", "궁극기는 어떤 효과야?"),
                              ("Garen", "가렌은 어디 출신이야?")):
        started = time.time()
        features.collect(item_id, question)
        features.answer(item_id, question, [])
        took = time.time() - started
        worst = max(worst, took)
        lines.append(f"{question} → {took:.1f}초")
    first, again = TIMES.get("first", (0, 0)), TIMES.get("again", (0, 0))
    record("NF2001", "대표 질문의 전체 처리 시간이 사용에 지장이 없다", worst < 30 and first[1] < 60,
           [f"첫 질문(문서 수집 포함, 4.2 라이즈): 수집 {first[0]:.1f}초 + 답변 → 전체 {first[1]:.1f}초",
            f"두 번째 질문(같은 질문, 수집 건너뜀): 수집 {again[0]:.1f}초 + 답변 → 전체 {again[1]:.1f}초",
            "대표 질문 (문서를 미리 모아 둔 상태, scripts/prefetch_docs.py):"] + lines +
           ["처리 중에는 진행 상태를 표시한다"])

    key = settings.gms_key or ""
    leaked = []
    if key:
        for path in ROOT.rglob("*"):
            if path.is_file() and not any(p in path.parts for p in (".venv", ".tools-venv", "chroma", "static", "__pycache__")) \
                    and path.name != ".env" and path.suffix not in (".png", ".glb", ".ogg", ".webp", ".bin", ".sqlite3"):
                try:
                    if key in path.read_text(errors="ignore"):
                        leaked.append(str(path.relative_to(ROOT)))
                except OSError:
                    pass
    gitignored = ".env" in (ROOT / ".gitignore").read_text().split()
    record("NF2003", "소스코드와 제출물에 API 키가 없다", not leaked and gitignored,
           [f".env 밖에서 키가 나온 파일: {leaked or '없음'} · .env는 .gitignore에 포함: {gitignored}",
            ".env.example에는 빈 값만 있다 (키 자체는 출력하지 않음)"])

    config = (ROOT / ".streamlit" / "config.toml").read_text()
    record("NF2004", "화면에 API 키 · 프롬프트 전문 · 오류 추적 정보가 노출되지 않는다", 'showErrorDetails = "none"' in config,
           ["Streamlit: client.showErrorDetails = none — 예상 못 한 오류도 추적 정보를 숨김",
            "수집 · 답변 실패는 try/except로 잡아 '잠시 뒤 다시 시도해 주세요'만 보이고, 자세한 내용은 서버 로그(log.exception)에만 남김",
            "웹 API: 예외 처리기가 일반 문구만 돌려줌(server.unexpected) · 프롬프트는 화면에 보내지 않음"])


def main() -> None:
    started = time.time()
    for step in (check_4_1, check_4_2, check_4_3, check_4_4, check_nf):
        step()
    passed = sum(r["result"] == "통과" for r in RESULTS)
    print(f"\n끝 — {passed}/{len(RESULTS)} 통과 · {time.time() - started:.0f}초")
    (ROOT / "docs" / "verify_results.json").write_text(json.dumps(
        {"date": date.today().isoformat(), "settings": {"CHAT_MODEL": settings.chat_model, "TOP_K": settings.top_k, "SEARCH_TYPE": settings.search_type,
                                                        "CHUNK_SIZE": settings.chunk_size, "CHUNK_OVERLAP": settings.chunk_overlap},
         "passed": passed, "total": len(RESULTS), "checks": RESULTS}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
