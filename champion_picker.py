"""사이드바 챔피언 검색 드롭다운 (UI 영역 — st.components.v2 사용자 컴포넌트).

Streamlit 기본 선택 상자(selectbox)는 한글 입력 중 Enter를 누르면 조합 중이던 마지막 글자('트리스타나'의 '나')가
선택 뒤에 새 검색어로 들어가 다른 챔피언(나미)이 골라진다. 그래서 검색창 · 드롭다운을 직접 만든다.

    - 검색창을 누르면 전체 목록(가나다순, 얼굴 아이콘 · 역할)이 열린다 — 이름을 몰라도 훑어보고 고를 수 있다
    - 역할 버튼으로 좁히기 (전사 · 마법사 · …)
    - 글자를 칠 때마다 바로 거른다: 정확한 이름 · 영문 ID → 이름에 포함 → 줄임말(자모 순서: 트타 · 몰가 · 블츠)
    - ↑ ↓ 로 이동, Enter · 클릭으로 고르기, Esc로 닫기. 한글 조합 중 Enter는 조합이 끝난 뒤 처리한다

    pick(items, selected) → 이번 실행에서 새로 고른 챔피언 ID (없으면 None)
"""

from pathlib import Path

import streamlit as st

import assets3d

ROLES = ["전사", "마법사", "암살자", "탱커", "원거리 딜러", "서포터"]

CSS = """
:host { display: block; font-family: inherit; }
.wrap { position: relative; }
label { display: block; font-size: 14px; color: var(--st-text-color); margin: 0 0 6px; }
input {
  width: 100%; box-sizing: border-box; padding: 9px 12px; font: inherit; font-size: 14px;
  color: var(--st-text-color); background: var(--st-secondary-background-color);
  border: 1px solid #3c3c41; border-radius: 6px; outline: none;
}
input:focus { border-color: var(--st-primary-color); }
input::placeholder { color: #8c8c96; }
.panel { margin-top: 6px; border: 1px solid #3c3c41; border-radius: 6px; background: #091428; overflow: hidden; }
.panel[hidden] { display: none; }
.roles { display: flex; flex-wrap: wrap; gap: 4px; padding: 8px; border-bottom: 1px solid #1e2328; }
.roles button {
  font: inherit; font-size: 12px; padding: 3px 8px; border-radius: 999px; cursor: pointer;
  color: #a09b8c; background: transparent; border: 1px solid #3c3c41;
}
.roles button[aria-pressed="true"] { color: #010a13; background: var(--st-primary-color); border-color: var(--st-primary-color); }
.list { max-height: 300px; overflow-y: auto; margin: 0; padding: 4px 0; list-style: none; }
.list li { display: flex; align-items: center; gap: 8px; padding: 5px 8px; cursor: pointer; }
.list li[aria-selected="true"] { background: rgba(200, 170, 110, .18); }
.list img { width: 28px; height: 28px; border-radius: 4px; flex: none; border: 1px solid #463714; }
.list .name { color: #f0e6d2; font-size: 14px; }
.list .meta { color: #8c8c96; font-size: 12px; margin-left: auto; text-align: right; white-space: nowrap; }
.empty { padding: 10px; color: #8c8c96; font-size: 13px; }
.count { padding: 4px 10px 6px; color: #8c8c96; font-size: 12px; border-top: 1px solid #1e2328; }
"""

HTML = """
<div class="wrap">
  <label for="q">질문할 챔피언</label>
  <input id="q" type="text" autocomplete="off" spellcheck="false" placeholder="챔피언 검색"
         role="combobox" aria-expanded="false" aria-controls="list" aria-autocomplete="list">
  <div class="panel" hidden>
    <div class="roles"></div>
    <ul class="list" id="list" role="listbox"></ul>
    <div class="count"></div>
  </div>
</div>
"""

JS = r"""
const { squash, search } = ChampionSearch;   // web/champion_search.js (앞에 끼워 넣는다)

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement;
  const input = root.querySelector("#q");
  const panel = root.querySelector(".panel");
  const list = root.querySelector(".list");
  const rolesBox = root.querySelector(".roles");
  const count = root.querySelector(".count");

  const items = [...data.items].sort((a, b) => a.name.localeCompare(b.name, "ko"));
  const selected = items.find((it) => it.id === data.selected);
  if (!selected) window.__rlVoiceLast = null;   // 첫 화면: 같은 챔피언을 다시 골라도 선택 대사가 나오게 (web/champion_voice.js)
  let role = null, shown = [], active = 0, composing = false, enterAfterCompose = false;
  // typed: 검색창을 누른 뒤 직접 입력했는지 — 아니면 고른 이름이 들어 있어도 전체 목록을 보여 준다. moved: 화살표로 후보를 옮겼는지
  let typed = false, moved = false;
  // Streamlit은 다시 실행할 때마다 이 함수를 같은 검색창에 또 부른다(정리 함수가 불리지 않을 때도 있다).
  // 이전 실행의 이벤트가 남으면 Enter 한 번에 예전 후보까지 골라져 덮어쓰므로, 검색창에 붙여 둔 이전 것을 먼저 뗀다
  input._pickerAbort?.abort();
  const ac = new AbortController();
  input._pickerAbort = ac;
  const on = (type, fn) => input.addEventListener(type, fn, { signal: ac.signal });

  rolesBox.replaceChildren(...data.roles.map((r) => {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = r; b.setAttribute("aria-pressed", "false");
    b.addEventListener("mousedown", (e) => e.preventDefault());   // 검색창 포커스 유지
    b.addEventListener("click", () => {
      role = role === r ? null : r;
      rolesBox.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x.textContent === role)));
      render();
    });
    return b;
  }));

  const render = () => {
    const pool = role ? items.filter((it) => it.roles.includes(role)) : items;
    shown = search(typed ? input.value : "", pool);
    active = Math.min(active, Math.max(shown.length - 1, 0));
    list.replaceChildren(...shown.map((it, i) => {
      const li = document.createElement("li");
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", String(i === active));
      li.innerHTML = `<img alt="" loading="lazy"><span class="name"></span><span class="meta"></span>`;
      li.querySelector("img").src = it.icon;
      li.querySelector(".name").textContent = it.name;
      li.querySelector(".meta").textContent = it.roles.join(" · ");
      li.title = `${it.name} — ${it.title}`;
      li.addEventListener("mousedown", (e) => e.preventDefault());
      li.addEventListener("click", () => choose(it));
      li.addEventListener("mousemove", () => { if (active !== i) { active = i; mark(); } });
      return li;
    }));
    if (!shown.length) list.innerHTML = `<li class="empty">찾는 챔피언이 없습니다</li>`;
    count.textContent = `${shown.length}명${role ? ` · ${role}` : ""}`;
  };
  const mark = () => {
    list.querySelectorAll("li[role=option]").forEach((li, i) => li.setAttribute("aria-selected", String(i === active)));
    list.querySelectorAll("li[role=option]")[active]?.scrollIntoView({ block: "nearest" });
  };
  const open = () => { panel.hidden = false; input.setAttribute("aria-expanded", "true"); render(); };
  const close = () => {
    panel.hidden = true; input.setAttribute("aria-expanded", "false");
    input.value = selected ? selected.name : "";
  };
  let pendingEnter = null;   // 조합이 끝난 뒤 처리하려고 미뤄 둔 Enter
  // Enter로 고르기. 이미 고른 뒤 늦게 도착한 Enter(맥 크롬은 조합 중 Enter가 두 번 온다)나 빈 검색어로는 고르지 않는다
  //   — 고르면 검색창이 비워지므로, 늦은 Enter가 전체 목록 맨 앞(가렌)을 고르는 문제가 있었다
  const enterPick = () => {
    clearTimeout(pendingEnter); pendingEnter = null;
    if (panel.hidden) return;
    if (!moved && !squash(input.value)) return;
    typed = typed || !!squash(input.value);
    render();
    choose(shown[active]);
  };
  const choose = (it) => {
    clearTimeout(pendingEnter); pendingEnter = null;
    if (!it) return;
    input.value = it.name;
    panel.hidden = true; input.setAttribute("aria-expanded", "false");
    input.blur();
    setTriggerValue("picked", it.id);
    closeSidebarOnMobile();
  };
  // 좁은 화면(모바일)에서는 사이드바가 본문을 덮는다 → 고른 뒤 닫아서 바로 챔피언 화면이 보이게 한다
  const closeSidebarOnMobile = () => {
    const sidebar = document.querySelector('[data-testid="stSidebar"]');
    const main = document.querySelector('[data-testid="stMain"]');
    if (!sidebar || !main) return;
    const covers = main.getBoundingClientRect().left < sidebar.getBoundingClientRect().right - 1;
    if (covers) document.querySelector('[data-testid="stSidebarCollapseButton"] button')?.click();
  };

  input.value = selected ? selected.name : "";
  if (root.activeElement === input) input.blur();   // 고른 뒤 다시 그려질 때 포커스가 남아 있지 않게
  const fresh = () => { input.select(); typed = false; moved = false; active = 0; open(); };
  on("focus", fresh);
  on("mousedown", () => { if (panel.hidden && root.activeElement === input) fresh(); });   // 포커스가 남은 채 다시 누를 때
  on("blur", close);
  on("input", () => { typed = true; active = 0; if (panel.hidden) open(); else render(); });
  on("compositionstart", () => { composing = true; });
  on("compositionend", () => {
    composing = false;
    // 조합 중에 누른 Enter는 조합이 끝난 글자로 다시 거른 뒤 처리한다 (트리스타나 → 나미 문제 방지).
    // 마지막 글자가 입력칸에 반영된 뒤(input 이벤트 다음) 처리하도록 한 박자 늦춘다
    if (enterAfterCompose) { enterAfterCompose = false; clearTimeout(pendingEnter); pendingEnter = setTimeout(enterPick, 0); }
  });
  on("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      // 브라우저 · 입력기마다 순서가 다르다: 조합 중 Enter(→ 조합이 끝날 때 처리) 또는 조합이 끝난 뒤 keyCode 229인 Enter(→ 바로 처리)
      if (e.isComposing || composing) { enterAfterCompose = true; return; }
      if (!typed && !moved) { input.blur(); return; }   // 입력 · 이동 없이 Enter → 그대로 닫기
      enterPick();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (e.isComposing) return;
      e.preventDefault();
      if (panel.hidden) open();
      moved = true;
      active = Math.max(0, Math.min(shown.length - 1, active + (e.key === "ArrowDown" ? 1 : -1)));
      mark();
    } else if (e.key === "Escape") {
      input.blur();
    }
  });
  return () => ac.abort();
}
"""

# 검색 규칙은 웹 화면과 같은 파일을 쓴다
SEARCH_JS = (Path(__file__).parent / "web" / "champion_search.js").read_text()
_component = st.components.v2.component("champion_picker", html=HTML, css=CSS, js=SEARCH_JS + "\n" + JS)


def pick(items: dict, selected: str | None) -> str | None:
    """챔피언 검색 드롭다운을 그리고, 이번 실행에서 새로 고른 챔피언 ID를 돌려준다."""
    data = {
        "items": [{"id": i, "name": it["name"], "title": it["title"], "roles": it["roles"], "icon": assets3d.icon_url(it)}
                  for i, it in items.items()],
        "selected": selected,
        "roles": ROLES,
    }
    result = _component(key="champion_picker", data=data, on_picked_change=lambda: None)
    return result.picked if result and result.picked != selected else None


# ── 첫 화면: 아이콘을 눌러 고르는 챔피언 묶음 ──────────────────────────
GRID_CSS = """
:host { display: block; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(72px, 1fr)); gap: 10px; }
button {
  display: grid; justify-items: center; gap: 4px; padding: 6px 2px; cursor: pointer; font: inherit;
  background: transparent; border: 1px solid transparent; color: #cdbe91;
}
button:hover, button:focus-visible { border-color: var(--st-primary-color); outline: none; background: rgba(200, 170, 110, .08); }
img { width: 56px; height: 56px; border: 1px solid #463714; }
span { font-size: 12px; line-height: 1.2; text-align: center; word-break: keep-all; }
"""

GRID_JS = r"""
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  let grid = parentElement.querySelector(".grid");
  if (!grid) { grid = document.createElement("div"); grid.className = "grid"; parentElement.appendChild(grid); }
  grid.replaceChildren(...data.items.map((it) => {
    const b = document.createElement("button");
    b.type = "button"; b.title = `${it.name} — ${it.title}`;
    b.innerHTML = `<img alt="" loading="lazy"><span></span>`;
    b.querySelector("img").src = it.icon;
    b.querySelector("span").textContent = it.name;
    b.addEventListener("click", () => setTriggerValue("picked", it.id));
    return b;
  }));
}
"""

_grid = st.components.v2.component("champion_grid", css=GRID_CSS, js=GRID_JS)


def grid(items: dict, ids: list[str], key: str) -> str | None:
    """챔피언 아이콘 묶음. 누른 챔피언 ID를 돌려준다."""
    data = {"items": [{"id": i, "name": items[i]["name"], "title": items[i]["title"], "icon": assets3d.icon_url(items[i])}
                      for i in ids if i in items]}
    result = _grid(key=key, data=data, on_picked_change=lambda: None)
    return result.picked if result else None
