"""Streamlit 화면 꾸미기 (UI 영역) — 리그 오브 레전드 클라이언트 느낌.

    짙은 남색 바탕 + 금색 테두리 + 마법공학 청록 강조, 챔피언 스플래시 · 로딩 일러스트.
    Riot 전용 글꼴(Beaufort · Spiegel)은 라이선스 때문에 쓰지 않고 Cinzel · Noto Serif KR로 대신한다.

화면 문구 · 데이터는 app.py가 정하고, 여기는 모양만 맡는다.
"""

import json
import re
from functools import lru_cache
from html import escape
from pathlib import Path

import streamlit as st

import assets3d

CHAMPION_3D_JS = Path(__file__).parent / "web" / "champion3d.js"   # 웹 화면과 같은 파일을 쓴다
CHAMPION_VOICE_JS = Path(__file__).parent / "web" / "champion_voice.js"


@lru_cache(maxsize=8)
def _read(path: Path, mtime: float) -> str:
    return path.read_text()


def web_file(path: Path) -> str:
    """배너에 끼워 넣는 웹 파일. 다시 그릴 때마다 디스크에서 읽지 않고, 파일이 바뀌었을 때만 다시 읽는다."""
    return _read(path, path.stat().st_mtime)
THREE_IMPORTS = {
    "three": "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/",
}

GOLD, GOLD_DARK, CREAM, HEXTECH = "#C8AA6E", "#785A28", "#F0E6D2", "#0AC8B9"
# 본문 글꼴: 시스템 글꼴(맥 Apple SD Gothic Neo · 윈도우 맑은 고딕) — 내려받지 않는다
SANS = 'system-ui, -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif'

KIND_COLORS = {
    "meta": "#C8AA6E", "item": "#E08A3C", "rune": "#5B9BE0",
    "universe": "#A98BE6", "patch": "#0AC8B9", "wiki": "#A09B8C",
}

CSS = f"""
<style>
/* 내려받는 글꼴은 제목용만: 로고 영문(Cinzel 700) · 명조(Noto Serif KR 700 · 900). 본문은 시스템 글꼴 (글꼴 데이터 932KB → 385KB) */
@import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@700&family=Noto+Serif+KR:wght@700;900&display=swap');

html, body, p, li, label, input, textarea, button, [data-testid="stMarkdownContainer"] {{ font-family: {SANS}; }}
/* Streamlit 아이콘은 아이콘 글꼴을 그대로 쓴다 (덮어쓰면 아이콘 이름이 글자로 보인다) */
[data-testid="stIconMaterial"], .material-symbols-rounded, [class*="material-symbols"] {{ font-family: "Material Symbols Rounded" !important; }}

/* 배경: 맵 위에 뜬 마법공학 빛 */
[data-testid="stAppViewContainer"] {{
  background:
    radial-gradient(1200px 500px at 70% -10%, rgba(10, 200, 185, 0.10), transparent 60%),
    radial-gradient(900px 600px at 0% 100%, rgba(200, 170, 110, 0.06), transparent 60%),
    #010A13;
}}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stSidebar"] {{
  background: linear-gradient(180deg, #091428 0%, #010A13 100%);
  border-right: 1px solid {GOLD_DARK};
}}

/* 제목: 금색 세리프 */
h1, h2, h3, h4 {{ font-family: "Noto Serif KR", serif !important; letter-spacing: -0.01em; }}
h1 {{ color: {CREAM} !important; }}
h2, h3 {{ color: {GOLD} !important; }}
[data-testid="stMarkdownContainer"] strong {{ color: {CREAM}; }}

.rl-brand {{
  font-family: "Cinzel", serif; font-weight: 700; font-size: 30px; letter-spacing: 0.12em;
  background: linear-gradient(180deg, #F0E6D2 0%, {GOLD} 55%, {GOLD_DARK} 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent; margin: 0;
}}
/* 로고(첫 화면으로 가는 버튼): 버튼 테두리 · 배경 없이 금색 글자만 */
.st-key-rl_brand button {{
  background: none !important; border: 0 !important; box-shadow: none !important; padding: 0 !important; min-height: 0;
  justify-content: flex-start;
}}
.st-key-rl_brand button p {{
  font-family: "Cinzel", serif !important; font-weight: 700 !important; font-size: 30px !important; letter-spacing: 0.12em;
  line-height: 1.1 !important; margin: 0;
  background: linear-gradient(180deg, #F0E6D2 0%, {GOLD} 55%, {GOLD_DARK} 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}}
.st-key-rl_brand button:hover p {{ filter: brightness(1.2); }}
.st-key-rl_brand button:focus-visible {{ outline: 1px solid {GOLD} !important; outline-offset: 4px; }}
.rl-tag {{ color: #A09B8C; font-size: 13px; margin: 2px 0 6px; }}
.rl-rule {{ height: 1px; margin: 10px 0 4px; background: linear-gradient(90deg, transparent, {GOLD}, transparent); }}

/* 버튼: 금테 (기본) · 마법공학 청록 (주요 동작) */
.stButton > button, .stFormSubmitButton > button {{
  background: #1E2328; color: #CDBE91; border: 2px solid {GOLD_DARK}; border-radius: 0;
  font-weight: 700; letter-spacing: 0.02em; transition: box-shadow .15s, color .15s, border-color .15s;
}}
.stButton > button:hover, .stFormSubmitButton > button:hover {{
  color: {CREAM}; border-color: {GOLD}; box-shadow: 0 0 10px rgba(200, 170, 110, .45), inset 0 0 8px rgba(200, 170, 110, .25);
}}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primaryFormSubmit"] {{
  background: linear-gradient(180deg, #0A323C 0%, #091428 100%); color: #CDFAFA; border-color: {HEXTECH};
}}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primaryFormSubmit"]:hover {{
  box-shadow: 0 0 14px rgba(10, 200, 185, .6), inset 0 0 10px rgba(10, 200, 185, .3); color: #FFFFFF;
}}

/* 입력 · 선택 상자 */
[data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-testid="stChatInput"] > div {{
  background: #0A1428 !important; border-color: {GOLD_DARK} !important; border-radius: 0 !important;
}}

/* 사이드바 메뉴 · 숫자 */
[data-testid="stSidebar"] [role="radiogroup"] label {{ padding: 4px 6px; border-left: 2px solid transparent; }}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {{
  border-left-color: {GOLD}; background: linear-gradient(90deg, rgba(200,170,110,.14), transparent);
}}
[data-testid="stMetricValue"] {{ font-family: "Cinzel", serif; color: {GOLD}; }}
[data-testid="stMetricLabel"] {{ color: #A09B8C; }}

/* 대화: 내 질문은 오른쪽 작은 말풍선, 답변은 왼쪽 청록 강조선 — 누가 말했는지 한눈에 구분되게 */
[data-testid="stChatMessage"] {{ background: transparent; border: 0; border-radius: 0; padding: 10px 4px; gap: 12px; }}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
  flex-direction: row-reverse; width: fit-content; max-width: min(78%, 680px); margin-left: auto;
}}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stChatMessageContent"] {{
  background: linear-gradient(180deg, rgba(200,170,110,.13), rgba(200,170,110,.06));
  border: 1px solid #463714; border-radius: 14px 2px 14px 14px; padding: 9px 14px; color: {CREAM};
}}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) [data-testid="stChatMessageContent"] {{
  border-left: 2px solid rgba(10, 200, 185, .55); padding: 2px 0 2px 16px;
}}
[data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"] {{
  border-radius: 50%; width: 34px; height: 34px; min-width: 34px;
}}
[data-testid="stChatMessageAvatarUser"] {{ background: #1E2328 !important; border: 1px solid {GOLD}; color: {GOLD} !important; }}
[data-testid="stChatMessageAvatarAssistant"] {{
  background: radial-gradient(circle at 50% 35%, #0A5A5F, #0A323C) !important; border: 1px solid {HEXTECH};
  color: #CDFAFA !important; box-shadow: 0 0 10px rgba(10, 200, 185, .35);
}}
[data-testid="stChatMessageAvatarUser"] *, [data-testid="stChatMessageAvatarAssistant"] * {{ color: inherit !important; fill: currentColor; }}
/* 답변 안의 진행 상태 · 펼침 영역은 겹테두리 없이 가볍게 */
[data-testid="stChatMessage"] [data-testid="stExpander"] details {{ border-color: #1E2328; background: rgba(1,10,19,.45); }}

/* 예시 질문 버튼 (st.pills) */
[data-testid="stPills"] button, [data-testid="stButtonGroup"] button {{
  border-radius: 999px !important; border: 1px solid #463714 !important; background: rgba(9,20,40,.7) !important; color: #CDBE91 !important;
}}
[data-testid="stPills"] button:hover, [data-testid="stButtonGroup"] button:hover {{ border-color: {GOLD} !important; color: {CREAM} !important; }}

/* 펼침 영역: 금테 패널 */
[data-testid="stExpander"] details {{ border: 1px solid #463714; border-radius: 0; background: rgba(9,20,40,.6); }}
[data-testid="stExpander"] summary:hover {{ color: {GOLD}; }}
hr {{ border-color: #463714 !important; }}

/* 조건 탐색 카드: 로딩 화면 일러스트 */
.rl-card {{
  position: relative; aspect-ratio: 308 / 420; overflow: hidden; margin-bottom: 8px;
  border: 2px solid {GOLD_DARK}; box-shadow: 0 0 0 1px #010A13, 0 0 0 3px #3C3C41;
  background-size: cover; background-position: center 12%;
}}
.rl-card::after {{ content: ""; position: absolute; inset: 0; background: linear-gradient(0deg, #010A13 2%, rgba(1,10,19,.6) 30%, transparent 55%); }}
.rl-card-body {{ position: absolute; left: 0; right: 0; bottom: 0; padding: 12px; z-index: 1; text-align: center; }}
.rl-card-name {{ font-family: "Noto Serif KR", serif; font-weight: 900; font-size: 22px; color: {CREAM}; margin: 0; }}
.rl-card-title {{ color: {GOLD}; font-size: 12px; letter-spacing: .15em; margin: 0 0 6px; }}
.rl-card-meta {{ color: #A09B8C; font-size: 11px; margin: 0; }}
.rl-reason {{ font-size: 13px; color: #A09B8C; margin: 0 0 8px; min-height: 3.2em; }}

/* 근거 목록 */
.rl-sources {{ display: grid; gap: 6px; }}
.rl-source {{ display: grid; grid-template-columns: auto auto 1fr auto; gap: 10px; align-items: center;
  padding: 7px 10px; background: rgba(1,10,19,.7); border: 1px solid #1E2328; border-left: 3px solid var(--k); font-size: 14px; }}
.rl-source .no {{ font-family: "Cinzel", serif; color: var(--k); font-weight: 700; }}
.rl-source .kind {{ font-size: 11px; color: var(--k); border: 1px solid var(--k); padding: 1px 6px; white-space: nowrap; }}
.rl-source .title {{ color: {CREAM}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.rl-source a {{ color: {HEXTECH} !important; font-size: 13px; text-decoration: none; }}

.rl-legal {{ font-size: 11px; color: #5B5A56; line-height: 1.5; }}

/* Streamlit 기본 문단 스타일(p 글자 크기 · 여백)보다 앞서도록 한 번 더 지정 */
[data-testid="stMarkdownContainer"] p.rl-brand {{ font-size: 30px !important; line-height: 1.1 !important; margin: 0 !important; }}
[data-testid="stMarkdownContainer"] p.rl-tag {{ font-size: 13px !important; line-height: 1.5 !important; margin: 4px 0 0 !important; }}
[data-testid="stMarkdownContainer"] p.rl-card-name {{ font-size: 22px !important; line-height: 1.2 !important; margin: 0 !important; font-weight: 900 !important; }}
[data-testid="stMarkdownContainer"] p.rl-card-title {{ font-size: 11px !important; margin: 0 0 4px !important; }}
[data-testid="stMarkdownContainer"] p.rl-card-meta {{ font-size: 11px !important; margin: 0 !important; }}
[data-testid="stMarkdownContainer"] p.rl-reason {{ font-size: 13px !important; line-height: 1.5 !important; min-height: 4.5em;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
[data-testid="stMarkdownContainer"] p.rl-legal {{ font-size: 11px !important; line-height: 1.5 !important; }}
</style>
"""


_BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)


def answer(text: str) -> None:
    """LLM 답변 표시. 마크다운의 굵게(**…**)는 닫는 ** 바로 뒤에 한글 조사가 붙으면('**하향(630 → 610)**되었습니다')
    굵게 처리되지 않고 별표가 그대로 보인다. 그래서 굵게만 HTML로 직접 바꾸고, 짝이 안 맞아 남은 **는 지운다.
    답변 속 HTML은 글자로 보이도록 먼저 이스케이프한다(문서에서 온 내용이 페이지에 끼어들지 않게)."""
    safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe = _BOLD.sub(lambda m: f"<strong>{m.group(1)}</strong>", safe).replace("**", "")
    st.markdown(safe, unsafe_allow_html=True)


def inject() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def brand(name: str, tagline: str, on_click=None) -> None:
    """서비스 이름 + 한 줄 소개. 이름은 버튼이라 누르면 on_click(첫 화면으로)이 불린다 — 모양은 로고 글자 그대로."""
    st.button(name.upper(), key="rl_brand", on_click=on_click)
    st.markdown(f'<p class="rl-tag">{escape(tagline)}</p><div class="rl-rule"></div>', unsafe_allow_html=True)


def _pips(level: int, prefix: str = "") -> str:
    if not level:
        return ""
    return f'<span class="{prefix}pips">' + "".join(f'<i class="{"on" if n <= level else ""}"></i>' for n in range(1, 11)) + "</span>"


HERO_CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@700;900&display=swap');
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; background: transparent; font-family: {SANS}; }}
.hero {{ position: relative; height: 340px; overflow: hidden; border: 1px solid {GOLD_DARK};
  box-shadow: 0 0 0 1px #010A13, 0 0 0 3px #463714; background: #010A13 center 18% / cover no-repeat; }}
.hero::before {{ content: ""; position: absolute; inset: 0;
  background: linear-gradient(90deg, #010A13 0%, rgba(1,10,19,.9) 30%, rgba(1,10,19,.55) 58%, rgba(1,10,19,.82) 100%),
              linear-gradient(0deg, rgba(1,10,19,.9) 0%, transparent 50%); }}
.hero.no-model::before {{ background: linear-gradient(90deg, #010A13 0%, rgba(1,10,19,.88) 32%, rgba(1,10,19,.2) 75%),
              linear-gradient(0deg, rgba(1,10,19,.85) 0%, transparent 45%); }}
.body {{ position: relative; padding: 36px 32px; max-width: 54%; }}
.title {{ font-family: "Noto Serif KR", serif; font-weight: 700; color: {GOLD}; font-size: 14px; letter-spacing: .3em; margin: 0 0 4px; }}
.name {{ font-family: "Noto Serif KR", serif; font-weight: 900; color: {CREAM}; font-size: 52px; line-height: 1.05; margin: 0 0 16px;
  text-shadow: 0 2px 12px rgba(0,0,0,.8); }}
.chips {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
.chip {{ font-size: 12px; padding: 3px 9px; border: 1px solid {GOLD_DARK}; color: #CDBE91; background: rgba(1,10,19,.6); }}
.pips {{ display: inline-flex; gap: 3px; margin-left: 6px; vertical-align: middle; }}
.pips i {{ width: 7px; height: 12px; background: #1E2328; border: 1px solid #3C3C41; transform: skewX(-12deg); }}
.pips i.on {{ background: linear-gradient(180deg, #CDFAFA, {HEXTECH}); border-color: {HEXTECH}; box-shadow: 0 0 6px rgba(10,200,185,.6); }}
.holo {{ position: absolute; right: 0; top: 0; width: 48%; height: 100%;
  background: radial-gradient(closest-side at 50% 75%, rgba(200,170,110,.18), transparent 75%); }}
.holo canvas {{ width: 100%; height: 100%; display: block; }}
.hint {{ position: absolute; right: 10px; bottom: 8px; max-width: 46%; text-align: right; font-size: 12px; color: #A09B8C;
  display: flex; gap: 8px; align-items: center; justify-content: flex-end;
  padding: 5px 9px; background: rgba(1,10,19,.85); border: 1px solid #1E2328; }}
.hint.warn {{ color: #E8A87C; }}
.hint.fail {{ color: #F0A08C; }}
.hint .bar {{ width: 90px; height: 4px; background: #1E2328; border: 1px solid #3C3C41; flex: none; }}
.hint .bar i {{ display: block; height: 100%; width: 0; background: {HEXTECH}; transition: width .3s; }}
.retry {{ font: inherit; font-size: 12px; font-weight: 700; color: #CDFAFA; background: #0A323C; border: 1px solid {HEXTECH};
  padding: 3px 10px; cursor: pointer; }}
/* 선택 대사: 오른쪽 위 작은 버튼 두 개 (▶ 대사 · 🔊/🔇) */
.voice {{ position: absolute; right: 10px; top: 10px; z-index: 2; display: flex; gap: 6px; }}
.voice button {{ font: inherit; font-size: 12px; color: #CDBE91; background: rgba(1,10,19,.8); border: 1px solid {GOLD_DARK};
  padding: 4px 9px; cursor: pointer; }}
.voice button:hover, .voice button:focus-visible {{ color: {CREAM}; border-color: {GOLD}; outline: none; }}
.voice button.nudge {{ color: #CDFAFA; border-color: {HEXTECH}; box-shadow: 0 0 8px rgba(10,200,185,.5); }}
@media (max-width: 640px) {{ .body {{ max-width: 100%; padding: 24px 18px; }} .name {{ font-size: 38px; }} .holo, .hint {{ display: none; }} }}
"""


# 배너 3D 상태 표시 · 다시 시도 (mountChampion3D 콜백을 화면 문구로)
HERO_STATUS_JS = """
const hint = document.getElementById("hint"), canvas0 = document.getElementById("cv");
const mb = (n) => (n / 1048576).toFixed(n < 1048576 ? 2 : 1);
let dispose = () => {};
function show(cls, html) { hint.className = "hint " + cls; hint.innerHTML = html; }
function start(model) {
  dispose();
  const canvas = canvas0.cloneNode(); document.getElementById("cv").replaceWith(canvas);
  show("", "3D 모델 준비 중…");
  dispose = mountChampion3D(canvas, model, {
    onProgress: ({ loaded, total, slow }) => {
      const pct = total ? Math.min(99, Math.floor(loaded / total * 100)) : 0;
      const size = total ? `${mb(loaded)} / ${mb(total)}MB` : `${mb(loaded)}MB`;
      const text = slow ? `원본 서버가 느려 오래 걸리고 있어요 · ${pct}% · ${size}` : `3D 모델 불러오는 중 ${pct}% · ${size}`;
      show(slow ? "warn" : "", `<span>${text}</span><span class="bar"><i style="width:${pct}%"></i></span>`);
    },
    onReady: () => show("", "끌어서 돌려 보세요"),
    onFail: (why) => {
      show("fail", `<span>3D 모델을 불러오지 못했어요 — ${why}</span><button class="retry" type="button">다시 시도</button>`);
      hint.querySelector(".retry").onclick = () => start(model);
    },
  });
}
"""


def hero(card: dict) -> None:
    """선택한 챔피언 배너: 스플래시 아트 배경 + 이름 · 칭호 · 역할 · 지역 · 난이도 + 오른쪽에 3D 모델.
    모델이 없거나 불러오지 못하면 모델 자리를 숨기고 스플래시만 보인다."""
    chips = "".join(f'<span class="chip">{escape(r)}</span>' for r in card["roles"])
    chips += f'<span class="chip">{escape(card["region"])}</span>'
    chips += f'<span class="chip">난이도 {escape(card["difficulty_text"])}{_pips(card["difficulty"])}</span>'
    model = assets3d.model_for_view(card["id"], card.get("model") or [])
    has_model = bool(model.get("parts"))
    holo = ""
    if has_model:
        module = web_file(CHAMPION_3D_JS).replace("export function mountChampion3D", "function mountChampion3D")
        # 상태: 불러오는 중(진행률) → 오래 걸림(15초~) → 실패(45초 동안 진행 없음, 다시 시도) / 완료(조작 안내)
        holo = (
            '<div class="holo" id="holo"><canvas id="cv" aria-label="챔피언 3D 모델 (끌어서 돌리기)"></canvas></div>'
            '<div class="hint" id="hint" role="status" aria-live="polite">3D 모델 준비 중…</div>'
            '<script>'
            'window.addEventListener("error", (e) => { const h = document.getElementById("hint");'
            ' h.className = "hint fail"; h.textContent = "3D 화면을 시작하지 못했습니다: " + (e.message || "스크립트 오류"); }, true);'
            '</script>'
            f'<script type="importmap">{json.dumps({"imports": THREE_IMPORTS})}</script>'
            f'<script type="module">{module}\n{HERO_STATUS_JS}\n'
            f'start({json.dumps(model)});</script>'
        )
    voice = ""
    voice_url = assets3d.voice_url(card["id"])
    if voice_url:   # 선택 대사: 이 챔피언을 처음 보여 줄 때 한 번 재생 (web/champion_voice.js)
        voice = (f'<div class="voice" id="voice"></div><script>{web_file(CHAMPION_VOICE_JS)}\n'
                 f'ChampionVoice.mount(document.getElementById("voice"), {json.dumps(card["id"])}, {json.dumps(voice_url)});</script>')
    html = (
        f'<style>{HERO_CSS}</style>'
        f'<div class="hero{"" if has_model else " no-model"}" style="background-image:url(\'{escape(card["splash"])}\')">'
        f'<div class="body"><p class="title">{escape(card["title"])}</p><p class="name">{escape(card["name"])}</p>'
        f'<div class="chips">{chips}</div></div>{holo}{voice}</div>'
    )
    # 우리 데이터(champions.json · models.json)로만 만든 HTML이라 st.iframe에 넣어도 안전하다.
    st.iframe(f"<!doctype html><html><head><meta charset='utf-8'></head><body>{html}</body></html>", height=348)


def skill_videos(videos: list[dict]) -> None:
    """질문한 스킬의 공식 영상 (롤 공식 홈페이지 영상). 소리 없이 반복 재생, 두 개까지 나란히."""
    if not videos:
        return
    st.caption("🎬 스킬 영상 (롤 공식 홈페이지)")
    for column, video in zip(st.columns(2), videos):   # 하나여도 절반 폭 — 답변 폭 전체를 차지하면 너무 크다
        with column:
            st.video(video["mp4"], format="video/mp4", loop=True, autoplay=True, muted=True)
            st.caption(video["label"])


def champion_card(card: dict) -> None:
    """조건 탐색 결과 카드: 로딩 화면 일러스트 위에 이름 · 칭호."""
    meta = f"{' · '.join(card['roles'])} · {card['region']}"
    st.markdown(
        f'<div class="rl-card" style="background-image:url(\'{escape(card["loading"])}\')"><div class="rl-card-body">'
        f'<p class="rl-card-title">{escape(card["title"])}</p><p class="rl-card-name">{escape(card["name"])}</p>'
        f'<p class="rl-card-meta">{escape(meta)}</p></div></div>'
        f'<p class="rl-reason">{escape(card["reason"])}</p>',
        unsafe_allow_html=True,
    )


def sources(cited: list[dict]) -> None:
    rows = []
    for s in cited:
        url = s["url"] if s["url"].startswith(("http://", "https://")) else ""
        link = f'<a href="{escape(url)}" target="_blank" rel="noopener">원문 ↗</a>' if url else ""
        rows.append(
            f'<div class="rl-source" style="--k:{KIND_COLORS.get(s["kind"], GOLD)}"><span class="no">{s.get("label", s["number"])}</span>'
            f'<span class="kind">{escape(s["kind_label"])}</span><span class="title">{escape(s["title"])}</span>{link}</div>'
        )
    st.markdown(f'<div class="rl-sources">{"".join(rows)}</div>', unsafe_allow_html=True)


def legal(text: str) -> None:
    st.markdown(f'<div class="rl-rule"></div><p class="rl-legal">{escape(text)}</p>', unsafe_allow_html=True)
