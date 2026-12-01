"""Rift Lab — Streamlit 화면 (UI 영역). 7단계 골격을 이어 쓴 프로젝트 본 파일.

    streamlit run app.py

화면은 그리기만 한다. 수집 · 색인 · 검색 · 생성은 ragapp 패키지가 맡는다. (NF2005)
"""

import logging

import streamlit as st

import champion_picker
import ui_theme
from ragapp import domain, features
from ragapp.config import MissingKeyError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")

PAGES = {
    "qa": "💬 질의응답",
    "play": f"🎮 {domain.FEATURES['play']['label']}",
    "counter": f"🛡️ {domain.FEATURES['counter']['label']}",
    "patch": f"📈 {domain.FEATURES['patch']['label']}",
    "story": f"📖 {domain.FEATURES['story']['label']}",
    "explore": "🔎 조건으로 찾기",
}
FEATURE_CAPTIONS = {
    "play": "스킬 설명과 Riot 공식 플레이 팁으로 이 챔피언을 하는 법을 정리합니다.",
    "counter": "스킬 설명과 Riot 공식 상대 팁으로 이 챔피언을 상대하는 법을 정리합니다.",
    "patch": "공식 패치 노트에서 이 챔피언의 변경을 모아 패치별로 상향 · 하향을 정리합니다.",
    "story": "공식 세계관(유니버스) 문서로 이 챔피언의 이야기와 세계관 속 위치를 정리합니다.",
}
FEATURE_PAGES = {PAGES[t]: t for t in FEATURE_CAPTIONS}

st.set_page_config(page_title=domain.SERVICE_NAME, page_icon="⚔️", layout="wide")
ui_theme.inject()


# ── 상태 준비 ───────────────────────────────────────────────────────
for name, default in {"histories": {}, "reports": {}, "explore_result": None, "item_id": None}.items():
    if name not in st.session_state:
        st.session_state[name] = default


def pick_item(item_id: str) -> None:
    """조건 탐색 카드 → 그 챔피언의 대화로 이동. 사이드바 검색 드롭다운(champion_picker)도 이 챔피언을 보여 준다."""
    st.session_state.item_id = item_id
    st.session_state.page = PAGES["qa"]


def ask_sample(key: str) -> None:
    """예시 질문 버튼 → 다음 실행에서 그 질문을 보낸다. 버튼 선택 표시는 바로 지운다."""
    st.session_state.pending_question = st.session_state[key]
    st.session_state[key] = None


def go_home() -> None:
    """로고 → 첫 화면(질의응답 · 챔피언 고르기 전). 대화 기록은 남겨 둔다."""
    st.session_state.item_id = None
    st.session_state.page = PAGES["qa"]
    st.session_state.explore_result = None


def clear_history() -> None:
    st.session_state.histories.pop(st.session_state.get("item_id"), None)


# ── 근거 표시 (F2008) ───────────────────────────────────────────────
def render_sources(cited: list[dict]) -> None:
    if not cited:
        st.caption("ⓘ 답변에 인용된 근거가 없습니다.")
        return
    with st.expander(f"답변에 사용한 근거 {len(cited)}건"):
        ui_theme.sources(cited)


def render_collection(info: dict | None) -> None:
    if not info:
        return
    with st.expander("문서 수집 내역", expanded=False):
        st.markdown(f"- 찾아본 출처 · 검색어: {', '.join(info['queries']) or '없음 (챔피언 정보만으로 답함)'}")
        if info["cached_queries"]:
            st.markdown(f"- 이미 수집한 검색어(건너뜀): {', '.join(info['cached_queries'])}")
        st.markdown(f"- 새로 색인한 문서: {', '.join(info['kept']) or '없음'} ({info['new_chunks']}청크)")
        if info["dropped"]:
            st.markdown(f"- 선별에서 버린 문서: {', '.join(info['dropped'])}")


def run_rag(item_id: str, question: str, history: list[dict], task: str = "qa") -> dict | None:
    """문서 수집(진행 상태 표시) → 답변 생성. 실패하면 안내만 보이고 None. (F2012 · NF2004)"""
    if task == "qa" and features.small_talk(item_id, question):   # 인사 · 감사는 문서 없이 바로 답한다
        return {**features.answer(item_id, question, history, task), "collection": None}
    info = None
    with st.status("관련 문서를 찾고 있습니다...", expanded=True) as status:
        try:
            info = features.collect(item_id, question, on_progress=lambda m: status.update(label=m), task=task,
                                    history=history)
            status.update(
                label=f"문서 수집 완료 — 새 문서 {len(info['kept'])}건 · 이미 수집한 검색어 {len(info['cached_queries'])}개",
                state="complete", expanded=False,
            )
            if info["kept"]:
                st.caption("수집한 문서: " + " · ".join(info["kept"]))
        except MissingKeyError:
            status.update(label="API 키가 없습니다", state="error")
            st.error(".env 에 GMS_KEY를 설정한 뒤 다시 실행해 주세요.")
            return None
        except Exception:
            log.exception("문서 수집 실패")
            status.update(label="문서 수집에 실패했습니다 — 이미 색인된 문서로 답합니다", state="error", expanded=False)

    with st.spinner("답변을 만드는 중..."):
        try:
            result = features.answer(item_id, question, history, task)
        except Exception:
            log.exception("답변 생성 실패")
            st.error("답변을 만들지 못했습니다. 잠시 뒤 다시 시도해 주세요.")
            return None
    result["collection"] = info
    return result


def champion_header(item: dict) -> None:
    ui_theme.hero(domain.item_card(item))


# ── 사이드바: 색인 상태 · 챔피언 선택 (F2002 · F2009 · F2012) ───────────
status = features.status()
items = domain.items_by_id()

with st.sidebar:
    ui_theme.brand(domain.SERVICE_NAME, "공식 패치 노트와 세계관 문서를 근거로 답하는 LoL 챔피언 지식 서비스",
                   on_click=go_home)
    col1, col2 = st.columns(2)
    col1.metric("챔피언 색인", f"{status['meta_count']:,}")
    col2.metric("문서 청크", f"{status['doc_count']:,}")

    if not status["key_ok"]:
        st.error("GMS_KEY가 없습니다. `.env`에 키를 넣고 앱을 다시 실행하세요.")
    if not items:
        st.error("챔피언 데이터가 없습니다. `python scripts/build_items.py`를 실행하세요.")
    elif status["meta_count"] == 0:
        st.warning("색인이 비어 있습니다. `python scripts/index_items.py`를 실행하세요.")

    st.radio("메뉴", list(PAGES.values()), key="page")
    # 한글 입력 중 Enter 문제 때문에 기본 선택 상자 대신 직접 만든 검색 드롭다운을 쓴다 (champion_picker.py)
    picked = champion_picker.pick(items, st.session_state.item_id)
    if picked:
        st.session_state.item_id = picked
        st.rerun()   # 검색창이 새로 고른 이름을 보여 주도록 한 번 더 그린다
    if st.session_state.page == PAGES["qa"]:
        st.button("이 챔피언 대화 지우기", on_click=clear_history, width="stretch")
    st.caption(f"Top-k {status['top_k']} · 청크 {status['chunk_size']}자 / 중복 {status['chunk_overlap']}자")

if status["disclaimer"]:
    st.warning(status["disclaimer"])

page = st.session_state.page
item_id = st.session_state.item_id
ready = status["key_ok"] and status["meta_count"] > 0


def need_item() -> bool:
    if not item_id:
        # 첫 화면: 최신 패치에서 바뀐 챔피언을 바로 고를 수 있게 보여 준다 (화면 폭과 상관없이 쓸 수 있게 '왼쪽' 같은 말은 쓰지 않는다)
        version, ids = domain.latest_patch_champions()
        st.markdown("#### 챔피언을 골라 시작하세요")
        st.caption("메뉴의 챔피언 검색(줄임말 가능)이나 '🔎 조건으로 찾기'로 고를 수 있어요.")
        if ids:
            st.markdown(f"**{version} 패치에서 바뀐 챔피언** — 누르면 바로 골라져요")
            picked = champion_picker.grid(items, ids, key="latest_patch_grid")
            if picked:
                st.session_state.item_id = picked
                st.rerun()
        return False
    if not ready:
        st.info("API 키와 색인을 먼저 준비해 주세요. (왼쪽 안내 참고)")
        return False
    return True


# ── 공통: 챔피언 배너 + 메뉴 제목 ──────────────────────────────────────
# 배너는 모든 메뉴에서 본문 맨 위에 둔다. Streamlit은 앞쪽 요소(메뉴 제목 등)가 바뀌면 뒤 요소를 새로 만들므로,
# 배너가 맨 앞이어야 같은 챔피언으로 메뉴를 옮겨도 배너(iframe)가 그대로 남아 3D 모델 · three.js를 다시 받지 않는다(실측).
show_item = page != PAGES["explore"] and bool(item_id) and ready
if show_item:
    champion_header(items[item_id])
st.header(page)
if page != PAGES["explore"] and not show_item:
    need_item()   # 첫 화면(챔피언 고르기) 또는 준비 안내

# ── 💬 질의응답 (F2009) ─────────────────────────────────────────────
if page == PAGES["qa"]:
    if show_item:
        history = st.session_state.histories.setdefault(item_id, [])

        pending = st.session_state.pop("pending_question", None)   # 예시 질문 버튼으로 보낸 질문
        samples = st.empty()   # 질문을 보내면 바로 지운다
        if not history and not pending:
            # 예시 질문: 누르면 바로 그 질문을 보낸다
            samples.pills("예시 질문", domain.SAMPLE_QUESTIONS, key=f"sample_{item_id}", on_change=ask_sample,
                     args=(f"sample_{item_id}",), label_visibility="collapsed")
        chat_area = st.container()   # 대화는 여기에 쌓고, 입력창은 그 아래에 둔다
        with chat_area:
            for message in history:
                with st.chat_message(message["role"]):
                    ui_theme.answer(message["content"])
                    if message["role"] == "assistant" and not message.get("small_talk"):
                        ui_theme.skill_videos(message.get("videos", []))
                        render_sources(message.get("cited", []))

        # 입력창을 컨테이너 안에 두면 화면 하단 고정이 아니라 대화 바로 아래에 놓인다.
        # 하단 고정 입력창은 본문 구조를 바꿔서, 다른 메뉴로 옮길 때 배너까지 새로 만들게 한다(실측).
        with st.container():
            question = st.chat_input("이 챔피언에 대해 궁금한 점을 물어보세요") or pending
        if question:
            samples.empty()
            with chat_area, st.chat_message("user"):
                st.markdown(question)
            with chat_area, st.chat_message("assistant"):
                result = run_rag(item_id, question, [{"role": m["role"], "content": m["content"]} for m in history])
                if result:
                    ui_theme.answer(result["answer"])
                    if not result.get("small_talk"):   # 인사 · 감사 답에는 근거를 붙이지 않는다
                        ui_theme.skill_videos(result.get("videos", []))
                        render_sources(result["cited"])
                    render_collection(result["collection"])
            if result:
                history.append({"role": "user", "content": question})
                history.append({"role": "assistant", "content": result["answer"], "cited": result["cited"],
                                "small_talk": result.get("small_talk", False),
                                "videos": result.get("videos", [])})

# ── 🎮 플레이 · 🛡️ 상대 · 📈 패치 · 📖 스토리 가이드 (F2010) ────────────
elif page in FEATURE_PAGES:
    task = FEATURE_PAGES[page]
    st.caption(FEATURE_CAPTIONS[task])
    if task in ("play", "counter"):
        st.caption("ⓘ 추천 빌드 · 스킬 순서 · 상성 승률은 공식 자료가 없는 통계 정보라 제공하지 않습니다.")
    if show_item:
        if st.button(f"{domain.FEATURES[task]['label']} 만들기", type="primary"):
            result = run_rag(item_id, features.task_question(task, ""), [], task=task)
            if result:
                st.session_state.reports[(task, item_id)] = result
        result = st.session_state.reports.get((task, item_id))
        if result:
            ui_theme.answer(result["answer"])
            render_sources(result["cited"])
            render_collection(result.get("collection"))

# ── 🔎 조건으로 찾기 (F2011) ────────────────────────────────────────
else:
    st.caption("원하는 챔피언의 조건을 자연어로 적으면 조건에 맞는 챔피언만 골라 보여 줍니다. "
               "포지션 · 역할 · 지역 · 종족(다르킨 · 바스타야) · 스킬 효과(기절 · 보호막 · 돌진 …) · AD/AP · 난이도 · 이름으로 찾을 수 있습니다.")
    with st.form("explore_form"):
        condition = st.text_input("조건", placeholder="예) 기절 있는 정글 챔피언 / 다르킨 챔피언 / 초보자용 원딜")
        submitted = st.form_submit_button("찾기", type="primary")
    if submitted and condition.strip():
        if not ready:
            st.info("API 키와 색인을 먼저 준비해 주세요. (왼쪽 안내 참고)")
        else:
            with st.spinner("조건에 맞는 챔피언을 고르는 중..."):
                try:
                    st.session_state.explore_result = {"condition": condition, **features.explore(condition)}
                except Exception:
                    log.exception("조건 탐색 실패")
                    st.error("탐색에 실패했습니다. 잠시 뒤 다시 시도해 주세요.")

    found = st.session_state.explore_result
    if found:
        more = f" (그중 {len(found['results'])}명 표시)" if found["total"] > len(found["results"]) else ""
        st.markdown(f"**'{found['condition']}'** 에 맞는 챔피언 {found['total']}명{more}")
        if found["applied"]:
            st.caption(f"적용한 조건: {found['applied']}")
        if found["unsupported"]:
            st.warning(f"데이터에 없어 반영하지 못한 조건: {', '.join(found['unsupported'])}")
        if not found["results"]:
            st.info("조건에 맞는 챔피언을 찾지 못했습니다. 조건을 바꿔 보세요.")
        columns = st.columns(4)
        for n, card in enumerate(found["results"]):
            with columns[n % 4]:
                ui_theme.champion_card(card)
                st.button("이 챔피언에 대해 질문하기", key=f"pick_{card['id']}",
                          on_click=pick_item, args=(card["id"],), width="stretch")

ui_theme.legal(status["notice"])
