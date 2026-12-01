// 챔피언 선택 대사 — 롤 클라이언트에서 챔피언을 고를 때처럼 배너가 나올 때 한 번 재생한다.
//   같은 챔피언이면 메뉴(질의응답 · 플레이 가이드 …)를 옮겨도 다시 재생하지 않는다. 다른 챔피언을 골랐다 돌아오면 다시 재생한다.
//   웹 화면은 <script>로 불러 전역 ChampionVoice를 쓰고, Streamlit 배너(iframe)는 이 파일 내용을 끼워 넣는다.
//   ▶ 대사: 다시 듣기 · 🔊/🔇: 고를 때 자동 재생 켜기/끄기(이 브라우저에 기억)
const ChampionVoice = (() => {
  // Streamlit 배너는 메뉴를 옮길 때마다 새 iframe으로 다시 그려진다 → '마지막으로 재생한 챔피언'은 바깥 창에 둔다
  const host = (() => { try { return window.top.document ? window.top : window; } catch { return window; } })();
  const KEY = "rl_voice_muted";
  const muted = () => { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } };
  const setMuted = (on) => { try { localStorage.setItem(KEY, on ? "1" : "0"); } catch { /* 저장 못 해도 이번 화면에서는 동작 */ } };

  let current = null;   // 지금 재생 중인 Audio (다른 챔피언을 고르면 멈춘다)
  const load = async (url) => {
    // 서버마다 .ogg 형식 표시가 달라서(Streamlit 정적 파일은 text/plain) 받은 뒤 형식을 직접 붙여 재생한다
    const response = await fetch(url);
    if (!response.ok) throw new Error(String(response.status));
    return URL.createObjectURL(new Blob([await response.arrayBuffer()], { type: "audio/ogg" }));
  };
  const play = async (url) => {
    host.__rlVoiceAudio?.pause();
    const audio = new Audio(await load(url));
    audio.volume = 0.8;
    host.__rlVoiceAudio = current = audio;
    await audio.play();   // 브라우저가 자동 재생을 막으면 여기서 실패 → 버튼으로 듣게 한다
  };

  // box: 버튼을 넣을 요소. id: 챔피언 ID. url: 음성 파일
  const mount = (box, id, url) => {
    if (!box || !url) return;
    box.innerHTML = `<button type="button" class="voice-play" title="선택 대사 듣기">▶ 대사</button>`
      + `<button type="button" class="voice-mute"></button>`;
    const playBtn = box.querySelector(".voice-play"), muteBtn = box.querySelector(".voice-mute");
    const paint = () => {
      const off = muted();
      muteBtn.textContent = off ? "🔇" : "🔊";
      muteBtn.title = off ? "고를 때 대사 자동 재생: 꺼짐 (누르면 켜기)" : "고를 때 대사 자동 재생: 켜짐 (누르면 끄기)";
      muteBtn.setAttribute("aria-label", muteBtn.title);
      muteBtn.setAttribute("aria-pressed", String(off));
    };
    paint();
    playBtn.onclick = () => play(url).catch(() => {});
    muteBtn.onclick = () => { setMuted(!muted()); paint(); if (muted()) current?.pause(); };
    if (host.__rlVoiceLast === id || muted()) return;   // 같은 챔피언이면 다시 재생하지 않는다
    host.__rlVoiceLast = id;
    play(url).catch(() => playBtn.classList.add("nudge"));   // 자동 재생이 막히면 버튼을 눈에 띄게
  };
  // 첫 화면 등 챔피언 선택이 풀리면, 다음에 같은 챔피언을 골라도 다시 재생되게
  const reset = () => { host.__rlVoiceLast = null; host.__rlVoiceAudio?.pause(); };
  return { mount, reset };
})();
