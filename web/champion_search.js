// 챔피언 이름 검색 — 웹 화면(app.js)과 Streamlit 검색 드롭다운(champion_picker.py)이 함께 쓴다.
//   정확히 같은 이름 · 영문 ID → 이름(또는 extra 값)에 포함 → 줄임말(자모 순서: 트타 · 몰가 · 블츠). 먼저 걸리는 단계만 쓴다.
//   웹은 <script>로 불러 전역 ChampionSearch를 쓰고, Streamlit은 이 파일 내용을 컴포넌트 JS 앞에 끼워 넣는다.
const ChampionSearch = (() => {
  const CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";
  const JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ";
  const JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ";

  const squash = (s) => s.replace(/\s+/g, "").toLowerCase();
  // 한글 음절 → 자모. '몰가' → 'ㅁㅗㄹㄱㅏ'
  const jamo = (s) => [...s].map((ch) => {
    const c = ch.charCodeAt(0) - 0xac00;
    if (c < 0 || c >= 11172) return ch;
    return CHO[Math.floor(c / 588)] + JUNG[Math.floor((c % 588) / 28)] + JONG[c % 28].trim();
  }).join("");
  // 줄임말: 입력 자모가 이름 자모 안에 같은 순서로 있으면 그 범위 길이(짧을수록 가깝다). 첫 자모는 같아야 한다
  const abbrevSpan = (q, name) => {
    const a = jamo(q), b = jamo(name);
    if (!a || !b || a[0] !== b[0]) return null;
    let pos = 0;
    for (const ch of a) { pos = b.indexOf(ch, pos); if (pos < 0) return null; pos += 1; }
    return pos;
  };
  const byName = (a, b) => a.name.localeCompare(b.name, "ko");

  // items: [{id, name, ...}]. extra(it): 이름 외에 포함 검색할 값(칭호 · 역할 · 지역 등) — 웹 필터용
  const search = (raw, items, extra = () => []) => {
    const q = squash(raw);
    if (!q) return items;
    const key = (it) => squash(it.name);
    const exact = items.filter((it) => q === key(it) || q === it.id.toLowerCase());
    if (exact.length) return exact;
    const contains = items.filter((it) => key(it).includes(q) || it.id.toLowerCase().includes(q)
      || extra(it).some((v) => squash(v).includes(q)));
    if (contains.length) return contains.sort((x, y) => (!key(x).startsWith(q)) - (!key(y).startsWith(q)) || byName(x, y));
    const scored = [];
    for (const it of items) {
      const span = abbrevSpan(q, key(it));
      const initials = it.name.split(/\s+/).map((w) => w[0]).join("");
      if (span !== null) scored.push([it, initials === q ? 0 : 1, span]);   // 마스터 이 → 마이 는 맨 앞
    }
    return scored.sort((x, y) => x[1] - y[1] || x[2] - y[2] || byName(x[0], y[0])).map((s) => s[0]);
  };

  return { squash, search };
})();
