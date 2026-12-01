// Rift Lab 웹 화면 (F2013). 서버 API: /api/status, /api/items, /api/collect, /api/answer, /api/explore
"use strict";

const MODES = {
  qa: { sub: "고른 챔피언에 대해 묻고, 답변에 쓴 근거를 함께 봅니다.", placeholder: "이 챔피언에 대해 궁금한 점을 물어보세요", send: "질문하기" },
  play: { sub: "스킬 설명과 Riot 공식 플레이 팁으로 이 챔피언을 하는 법을 정리합니다. 추천 빌드 · 스킬 순서는 공식 자료가 없어 제공하지 않습니다.", placeholder: "", send: "플레이 가이드 만들기" },
  counter: { sub: "스킬 설명과 Riot 공식 상대 팁으로 이 챔피언을 상대하는 법을 정리합니다. 상성 승률은 공식 자료가 없어 제공하지 않습니다.", placeholder: "", send: "상대 가이드 만들기" },
  patch: { sub: "공식 패치 노트에서 이 챔피언의 변경을 모아 패치별로 상향 · 하향을 정리합니다.", placeholder: "", send: "패치 변화 리포트 만들기" },
  story: { sub: "공식 세계관(유니버스) 문서로 이 챔피언의 이야기와 세계관 속 위치를 정리합니다.", placeholder: "", send: "스토리 가이드 만들기" },
  explore: { sub: "포지션 · 역할 · 지역 · 종족(다르킨 · 바스타야) · 스킬 효과 · AD/AP · 난이도 · 이름으로 챔피언을 찾습니다.", placeholder: "예) 기절 있는 정글 챔피언 / 다르킨 챔피언 / 초보자용 원딜", send: "찾기" },
};

const state = {
  items: [], byId: new Map(), itemId: null, mode: "qa", busy: false, samples: [],
  histories: {}, reports: {}, explore: null,
};

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
};

// ── API ──────────────────────────────────────────────
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "요청 형식이 올바르지 않습니다.");
    error.status = response.status;
    throw error;
  }
  return data;
}

// ── 답변 렌더링: 마크다운 일부 + [근거 N] + 패치 수치 변화(이전 ⇒ 이후) ──
function escapeHtml(text) {
  return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function inline(raw) {
  let html = escapeHtml(raw);
  // "레벨당 공격력: 3.5 ⇒ 3" → 이전 값은 지우고 새 값은 강조. ⇒ 와 → 모두 받는다.
  // 콜론 뒤의 값에만 쓴다 — 콜론이 없는 문장('… 40/65 ⇒ 35/60로 조정되었습니다')에 쓰면 문장 처음부터 취소선이 그어졌다
  html = html.replace(/([:：])(\s*)([^:：]+?)\s*(⇒|→|-&gt;)\s*([^[\n]+?)(?=\s*(\[근거|$))/, (_, colon, space, before, __, after) =>
    `${colon}${space || " "}<span class="diff"><del>${before}</del><span class="arrow">⇒</span><ins>${after}</ins></span>`);
  return html
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*\*/g, "")   // 짝이 안 맞아 남은 강조 기호는 지운다
    .replace(/\[근거([^\]]*)\]/g, (_, n) => `<span class="cite">근거 ${(n.match(/\d+/g) || []).join(",")}</span>`);
}
function heading(text) {
  const verdict = text.match(/(상향|하향|조정)\s*$/);
  const body = inline(verdict ? text.slice(0, verdict.index).replace(/[\s—-]+$/, "") : text);
  if (!verdict) return `<h3>${body}</h3>`;
  const cls = { 상향: "buff", 하향: "nerf", 조정: "adjust" }[verdict[1]];
  return `<h3>${body}<span class="verdict verdict-${cls}">${verdict[1]}</span></h3>`;
}
function renderMarkdown(text) {
  const out = [];
  let list = null, para = [];
  const flushPara = () => { if (para.length) { out.push(`<p>${inline(para.join(" "))}</p>`); para = []; } };
  const flushList = () => { if (list) { out.push(`<ul>${list.join("")}</ul>`); list = null; } };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) { flushPara(); flushList(); continue; }
    const h = line.match(/^#{1,4}\s+(.*)$/);
    const bullet = line.match(/^[-*•]\s+(.*)$/);
    if (h) { flushPara(); flushList(); out.push(heading(h[1])); }
    else if (bullet) { flushPara(); (list ||= []).push(`<li>${inline(bullet[1])}</li>`); }
    else { flushList(); para.push(line); }
  }
  flushPara(); flushList();
  return out.join("");
}

function safeUrl(url) {
  try { const u = new URL(url); return ["http:", "https:"].includes(u.protocol) ? u.href : null; }
  catch { return null; }
}

function sourceList(cited) {
  const wrap = el("div");
  if (!cited.length) { wrap.append(el("p", "no-cite", "답변에 인용된 근거가 없습니다.")); return wrap; }
  wrap.append(el("p", "sources-title", `답변에 사용한 근거 ${cited.length}건`));
  const list = el("ul", "sources");
  for (const s of cited) {
    const row = el("li", `source kind-${s.kind}`);
    row.append(el("span", "no", s.label || String(s.number)), el("span", "kind", s.kind_label), el("span", "title", s.title));
    const href = safeUrl(s.url);
    if (href) {
      const link = el("a", null, "원문");
      Object.assign(link, { href, target: "_blank", rel: "noopener" });
      row.append(link);
    }
    list.append(row);
  }
  wrap.append(list);
  return wrap;
}

// 질문한 스킬의 공식 영상 (롤 공식 홈페이지 영상) — 소리 없이 반복 재생. 불러오지 못하면 그 영상만 숨긴다
function skillVideos(videos) {
  const wrap = el("div", "skill-videos");
  wrap.append(el("p", "sources-title", "스킬 영상 (롤 공식 홈페이지)"));
  const row = el("div", "skill-video-row");
  for (const v of videos) {
    const fig = el("figure", "skill-video");
    const video = document.createElement("video");
    Object.assign(video, { autoplay: true, loop: true, muted: true, playsInline: true, preload: "metadata" });
    video.setAttribute("aria-label", v.label);
    for (const [src, type] of [[v.webm, "video/webm"], [v.mp4, "video/mp4"]]) {
      const source = document.createElement("source");
      Object.assign(source, { src, type });
      video.append(source);
    }
    video.lastElementChild.addEventListener("error", () => fig.remove());   // 마지막 형식(mp4)까지 실패하면 숨긴다
    fig.append(video, el("figcaption", "", v.label));
    row.append(fig);
  }
  wrap.append(row);
  return wrap;
}

function answerBlock(entry) {
  const wrap = el("article");
  if (entry.error) { wrap.append(el("p", "error", entry.error)); return wrap; }
  const body = el("div", "answer");
  body.innerHTML = renderMarkdown(entry.answer);
  wrap.append(body);
  if (entry.videos?.length) wrap.append(skillVideos(entry.videos));
  if (!entry.small_talk) wrap.append(sourceList(entry.cited));   // 인사 · 감사 답에는 근거 목록을 붙이지 않는다
  if (entry.collection?.kept?.length) {
    wrap.append(el("p", "collected", `이번에 수집한 문서: ${entry.collection.kept.join(", ")}`));
  }
  return wrap;
}

// ── 챔피언 고르기 ──────────────────────────────────────
function renderGrid() {
  const query = $("champ-filter").value.trim();
  const grid = $("champ-grid");
  // 이름 · 줄임말(트타 · 몰가) · 칭호 · 지역 · 역할로 찾는다 (champion_search.js — Streamlit과 같은 규칙)
  const shown = ChampionSearch.search(query, state.items, (c) => [c.title, c.region, ...c.roles]);
  grid.replaceChildren(...shown.map((c) => {
    const li = el("li"), b = el("button"), img = el("img");
    Object.assign(img, { src: c.icon, alt: c.name, loading: "lazy", width: 44, height: 44 });
    b.type = "button"; b.title = c.label;
    b.setAttribute("aria-pressed", String(c.id === state.itemId));
    b.addEventListener("click", () => { selectItem(c.id); if (state.mode === "explore") state.mode = "qa"; render(); });
    b.append(img); li.append(b);
    return li;
  }));
  if (!shown.length) grid.append(el("li", "grid-empty", "맞는 챔피언이 없습니다."));
}

function selectItem(id) {
  state.itemId = id;
  document.querySelectorAll("#champ-grid button").forEach((b) => b.setAttribute("aria-pressed", String(b.title === state.byId.get(id)?.label)));
}

// 3D 모델: 챔피언이 바뀔 때만 다시 만든다. 모델이 없거나 실패하면 자리를 숨긴다(스플래시만 보임).
let hologram = { id: null, dispose: () => {} };
async function showHologram(c) {
  if (hologram.id === c.id) return;
  hologram.dispose();
  hologram = { id: c.id, dispose: () => {} };
  const box = $("champ-holo");
  box.classList.remove("ready");
  box.hidden = matchMedia("(max-width: 760px)").matches;
  if (box.hidden) return;
  let model;
  try { model = await api(`/api/model/${encodeURIComponent(c.id)}`); } catch { model = { parts: [] }; }
  if (hologram.id !== c.id) return;
  if (!model.parts?.length) { box.hidden = true; return; }
  const status = $("holo-status");
  const show = (cls, nodes) => { status.className = `holo-status ${cls}`; status.replaceChildren(...nodes); };
  const mb = (n) => (n / 1048576).toFixed(n < 1048576 ? 2 : 1);
  const start = async () => {
    hologram.dispose();
    const old = box.querySelector("canvas");
    const canvas = old.cloneNode();
    old.replaceWith(canvas);
    show("", [el("span", null, "3D 모델 준비 중…")]);
    try {
      const { mountChampion3D } = await import("./champion3d.js");
      if (hologram.id !== c.id) return;
      hologram.dispose = mountChampion3D(canvas, model, {
        // 진행 · 지연 · 실패를 모두 글로 보여 준다 — '불러오는 중'에 멈춘 것처럼 보이지 않게
        onProgress: ({ loaded, total, slow }) => {
          const pct = total ? Math.min(99, Math.floor((loaded / total) * 100)) : 0;
          const size = total ? `${mb(loaded)} / ${mb(total)}MB` : `${mb(loaded)}MB`;
          const bar = el("span", "bar"), fill = el("i");
          fill.style.width = `${pct}%`;
          bar.append(fill);
          show(slow ? "warn" : "", [el("span", null, slow ? `원본 서버가 느려 오래 걸리고 있어요 · ${pct}% · ${size}` : `3D 모델 불러오는 중 ${pct}% · ${size}`), bar]);
        },
        onReady: () => { box.classList.add("ready"); show("", [el("span", null, "끌어서 돌려 보세요")]); },
        onFail: (why) => {
          const retry = el("button", null, "다시 시도");
          retry.type = "button";
          retry.addEventListener("click", start);
          show("fail", [el("span", null, `3D 모델을 불러오지 못했어요 — ${why}`), retry]);
        },
      });
    } catch {
      show("fail", [el("span", null, "3D 화면을 시작하지 못했습니다 (three.js를 받지 못함)")]);
    }
  };
  start();
}

function renderHead() {
  const c = state.byId.get(state.itemId);
  $("champ-head").hidden = !c || state.mode === "explore";
  if (!c) {   // 첫 화면: 숨겨진 배너의 3D 모델이 계속 그려지지 않게 정리하고, 다시 고르면 선택 대사가 나오게 한다
    hologram.dispose();
    hologram = { id: null, dispose: () => {} };
    ChampionVoice.reset();
    delete $("champ-voice").dataset.id;
    return;
  }
  // 선택 대사: 챔피언이 바뀔 때만 다시 단다 (같은 챔피언이면 기능 탭을 옮겨도 다시 재생하지 않음 — champion_voice.js)
  const voiceBox = $("champ-voice");
  if (voiceBox.dataset.id !== c.id) { voiceBox.dataset.id = c.id; ChampionVoice.mount(voiceBox, c.id, c.voice); }
  $("champ-head").style.backgroundImage = `url("${c.splash}")`;
  $("champ-title").textContent = c.title;
  $("champ-name").textContent = c.name;
  showHologram(c);
  const meta = $("champ-meta");
  meta.replaceChildren(document.createTextNode(`${c.roles.join(" · ")} · ${c.region} · 난이도 ${c.difficulty_text}`));
  const pips = el("span", "pips");
  pips.setAttribute("aria-hidden", "true");
  for (let i = 1; i <= 10; i++) pips.append(el("i", i <= c.difficulty ? "on" : ""));
  meta.append(pips);
}

// ── 화면 그리기 ───────────────────────────────────────
function emptyState(text, samples) {
  const box = el("div", "empty");
  box.append(el("p", null, text));
  if (samples) {
    const list = el("ul");
    for (const q of samples) {
      const li = el("li"), b = el("button", null, q);
      b.type = "button";
      b.addEventListener("click", () => { $("prompt").value = q; $("prompt").focus(); });
      li.append(b); list.append(li);
    }
    box.append(list);
  }
  return box;
}

function render() {
  const mode = MODES[state.mode];
  document.querySelectorAll(".mode").forEach((b) => {
    b.classList.toggle("is-active", b.dataset.mode === state.mode);
    b.setAttribute("aria-pressed", String(b.dataset.mode === state.mode));
  });
  $("mode-sub").textContent = mode.sub;
  renderHead();

  const prompt = $("prompt");
  const fixed = ["play", "counter", "patch", "story"].includes(state.mode);
  prompt.hidden = fixed;
  prompt.placeholder = mode.placeholder;
  $("send").textContent = mode.send;
  $("send").disabled = state.busy;
  $("clear").hidden = state.mode !== "qa" || !state.itemId;

  const feed = $("feed");
  feed.replaceChildren();
  if (state.mode === "explore") return renderExplore(feed);
  if (!state.itemId) { feed.append(emptyState("챔피언 목록에서 고르거나 '조건으로 찾기'로 찾아 보세요.")); return; }
  if (state.mode === "qa") {
    const history = state.histories[state.itemId] || [];
    if (!history.length) feed.append(emptyState("이런 질문을 해 보세요.", state.samples));
    for (const entry of history) feed.append(entry.role === "user" ? el("div", "turn-user", entry.content) : answerBlock(entry));
  } else {
    const report = state.reports[`${state.mode}:${state.itemId}`];
    feed.append(report ? answerBlock(report) : emptyState(`버튼을 누르면 ${mode.send.replace(" 만들기", "")}를 만듭니다.`));
  }
  feed.lastElementChild?.scrollIntoView({ block: "end", behavior: "smooth" });
}

function renderExplore(feed) {
  if (!state.explore) { feed.append(emptyState("조건을 적고 찾기를 눌러 보세요.")); return; }
  if (state.explore.error) { feed.append(el("p", "error", state.explore.error)); return; }
  const { condition, results, total, applied, unsupported } = state.explore;
  const more = total > results.length ? ` (그중 ${results.length}명 표시)` : "";
  feed.append(el("p", "sub", `'${condition}'에 맞는 챔피언 ${total}명${more}`));
  if (applied) feed.append(el("p", "sub", `적용한 조건: ${applied}`));
  if (unsupported?.length) feed.append(el("p", "error", `데이터에 없어 반영하지 못한 조건: ${unsupported.join(", ")}`));
  if (!results.length) { feed.append(emptyState("조건에 맞는 챔피언이 없습니다. 조건을 바꿔 보세요.")); return; }
  const grid = el("div", "results");
  for (const r of results) {
    const card = el("div", "result");
    const head = el("div", "result-head"), img = el("img"), names = el("div");
    Object.assign(img, { src: r.icon, alt: "", width: 48, height: 48 });
    names.append(el("h3", null, r.name), el("p", "meta", r.title));
    head.append(img, names);
    const ask = el("button", "ghost", "이 챔피언에 대해 질문하기");
    ask.type = "button";
    ask.addEventListener("click", () => { selectItem(r.id); setMode("qa"); });
    card.append(head, el("p", "meta", `${r.roles.join(" · ")} · ${r.region} · 난이도 ${r.difficulty_text}`), el("p", null, r.reason), ask);
    grid.append(card);
  }
  feed.append(grid);
}

// ── 진행 표시 (F2012) ─────────────────────────────────
function progress(step, detail = "") {
  const box = $("progress");
  box.hidden = !step;
  const order = ["collect", "answer"];
  box.querySelectorAll("li").forEach((li) => {
    const i = order.indexOf(li.dataset.step), now = order.indexOf(step);
    li.classList.toggle("is-now", i === now);
    li.classList.toggle("is-done", i < now);
  });
  $("progress-detail").textContent = detail;
}

function setBusy(busy) { state.busy = busy; $("send").disabled = busy; }

// ── 동작 ──────────────────────────────────────────────
async function runRag(task, input, history) {
  const request = { item_id: state.itemId, task, input, history };
  let collection = null;
  progress("collect", "공식 문서에서 근거를 모으는 중입니다. 처음 묻는 내용은 시간이 조금 걸립니다.");
  try {
    collection = await api("/api/collect", request);
  } catch (error) {
    if ([404, 422, 503].includes(error.status)) throw error;
    progress("answer", "문서 수집에 실패해 이미 색인된 문서로 답합니다.");
  }
  if (collection) {
    const skipped = collection.cached_queries.length ? ` · 이미 수집한 검색어 ${collection.cached_queries.length}개는 건너뜀` : "";
    progress("answer", `새 문서 ${collection.kept.length}건 색인${skipped}. 답변을 쓰는 중입니다.`);
  }
  return { ...(await api("/api/answer", request)), collection };
}

async function submit() {
  if (state.busy) return;
  const input = $("prompt").value.trim();
  const task = state.mode;

  if (task === "explore") {
    if (!input) return;
    setBusy(true);
    progress("answer", "조건에 맞는 챔피언을 고르는 중입니다.");
    try { state.explore = { condition: input, ...(await api("/api/explore", { condition: input })) }; }
    catch (error) { state.explore = { error: error.message }; }
    setBusy(false); progress(null); render();
    return;
  }
  if (!state.itemId || (task === "qa" && !input)) return;

  const itemId = state.itemId;
  setBusy(true);
  $("prompt").value = "";
  try {
    if (task === "qa") {
      const history = (state.histories[itemId] ||= []);
      const sent = history.filter((e) => !e.error).map((e) => ({ role: e.role, content: e.role === "user" ? e.content : e.answer }));
      history.push({ role: "user", content: input });
      render();
      try { history.push({ role: "assistant", ...(await runRag(task, input, sent)) }); }
      catch (error) { history.push({ role: "assistant", error: error.message }); }
    } else {
      try { state.reports[`${task}:${itemId}`] = await runRag(task, "", []); }
      catch (error) { state.reports[`${task}:${itemId}`] = { error: error.message }; }
    }
  } finally {
    setBusy(false); progress(null); render();
    refreshStatus().catch(() => {});
  }
}

function setMode(mode) { if (mode !== state.mode) $("prompt").value = ""; state.mode = mode; render(); $("prompt").focus(); }

async function refreshStatus() {
  const status = await api("/api/status");
  $("meta-count").textContent = status.meta_count.toLocaleString();
  $("doc-count").textContent = status.doc_count.toLocaleString();
  return status;
}

// ── 시작 ──────────────────────────────────────────────
async function init() {
  $("composer").addEventListener("submit", (e) => { e.preventDefault(); submit(); });
  $("prompt").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
  });
  document.querySelectorAll(".mode").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
  $("champ-filter").addEventListener("input", renderGrid);
  // 로고 → 첫 화면(질의응답 · 챔피언 고르기 전). 대화 기록은 남겨 둔다
  $("home").addEventListener("click", () => {
    $("champ-filter").value = "";
    selectItem(null);
    state.mode = "qa";
    renderGrid();
    render();
  });
  $("clear").addEventListener("click", () => { delete state.histories[state.itemId]; render(); });

  try {
    const [status, items] = await Promise.all([refreshStatus(), api("/api/items")]);
    state.items = items;
    for (const c of items) state.byId.set(c.id, c);
    state.samples = status.sample_questions || [];
    $("legal").textContent = status.notice || "";
    const notices = [];
    if (!status.key_ok) notices.push("GMS_KEY가 없습니다. 서버의 .env에 키를 넣고 서버를 다시 실행하세요.");
    if (status.meta_count === 0) notices.push("색인이 비어 있습니다. python scripts/index_items.py를 실행하세요.");
    $("notice").textContent = notices.join(" ");
    $("notice").hidden = !notices.length;
    if (status.disclaimer) { $("disclaimer").textContent = status.disclaimer; $("disclaimer").hidden = false; }
  } catch {
    $("notice").textContent = "서버에 연결하지 못했습니다. uvicorn server:app 이 실행 중인지 확인하세요.";
    $("notice").hidden = false;
  }
  renderGrid();
  render();
}

init();
