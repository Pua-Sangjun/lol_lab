# ⚔️ Rift Lab — RAG 기반 리그 오브 레전드 챔피언 지식 서비스

리그 오브 레전드 챔피언 173명의 정보(스킬 · Riot 공식 플레이 / 상대 팁), 아이템 225개 · 룬 62개, 공식 패치 노트, 공식 세계관(유니버스) 문서에서 근거를 찾아 질문에 답합니다. 답할 때는 근거 문서의 제목과 원문 링크를 함께 보여 줍니다.
AI 코어 프로젝트 2회차 결과물입니다.

- 필수 기능 F2001 ~ F2012를 모두 구현했습니다.
- 심화 기능 **F2013 ~ F2016을 모두** 구현했습니다.
  - F2013: 프론트엔드 직접 구현(HTML · CSS · JavaScript + FastAPI)
  - F2014: MMR 검색 — 유사도 검색과 비교해 이어진 청크(내용 중복) 13쌍 → 4쌍. [docs/MMR_비교.md](docs/MMR_비교.md)
  - F2015: 대표 질문 7개를 RAG 없이 / RAG로 답하게 해 비교했습니다 — 사실 정확성 0/6 → 6/6, 근거 제시 0/7 → 6/6. [docs/RAG_전후_비교.md](docs/RAG_전후_비교.md)
  - F2016: 챔피언 정보 · 유니버스 · 패치 노트 · 위키백과 · 아이템 · 룬을 함께 색인하고, 근거마다 출처 종류를 라벨 · 색으로 구분합니다. [설계문서 9-1](docs/RAG_파이프라인_설계문서.md)

> **왜 RAG가 필요한가.** "26.20 패치에서 애쉬는 뭐가 바뀌었어?"라고 물으면 두 답이 갈립니다.
> - **RAG 없이:** LLM이 "변경점이 없었다"고 **틀리게** 답했습니다.
> - **Rift Lab:** 패치 노트에서 "레벨당 공격력 증가량 3.5 ⇒ 3"을 찾아 근거와 함께 답했습니다. (2026-10-21 실측)

### 제공하지 않는 것

**추천 빌드(아이템 순서) · 스킬 선마 순서 · 추천 룬 세팅 · 챔피언 상성 승률**은 제공하지 않습니다. 이유는 다음과 같습니다.
- 이 정보는 실제 경기 통계에서만 나오며, Riot 공식 자료에는 없습니다.
- 통계 사이트(OP.GG 등)는 이용약관상 무단 수집이 금지되어 있습니다.
- 커뮤니티 위키의 빌드는 오래됐습니다(실측: 2019년에 없어진 맵 기준).

그래서 이런 질문에는 "공식 자료로 확인되지 않아 추천하지 않습니다"라고 밝히고, 스킬 · 공식 팁 · 아이템 효과 같은 사실만 안내합니다.
Riot 개발용 API 키를 받으면, 한국 상위 랭크 경기로 직접 통계를 내는 방식으로 추가할 수 있습니다. (2단계 · 미구현)

### 화면

- **LoL 클라이언트 느낌의 화면:** 짙은 남색 바탕, 금테, 마법공학 청록 강조색을 씁니다(`.streamlit/config.toml`, `ui_theme.py`).
- **챔피언 배너:** 챔피언을 고르면 스플래시 아트 배경 위에 **챔피언 3D 모델**이 금테 발판 위에서 돌아갑니다(`web/champion3d.js`, three.js). Streamlit과 웹 화면이 같은 파일을 씁니다.
  - 원래 색 텍스처에 조명(주광 · 가장자리 빛 · 주변광)을 줍니다.
  - 마우스로 끌어 돌려 볼 수 있습니다.
  - 게임 설정(`initialSubmeshToHide`)을 따라 변신 · 스킬 전용 부품은 숨깁니다.
  - 모델이 없거나 불러오지 못하면 스플래시만 보입니다.
  - **움직이는 모델(선택):** 이 컴퓨터에 LoL이 설치되어 있으면 `scripts/build_animated.py`가 설치된 게임 파일에서 기본 스킨의 모델 · 뼈대 · 대기 동작만 꺼내 glTF(.glb)로 만듭니다. 화면은 glb가 있으면 **무기를 든 대기 동작**으로, 없으면 정지 모델로 보여 줍니다.
    ```bash
    python3 -m venv .tools-venv && .tools-venv/bin/pip install pyritofile xxhash pyzstd numpy requests   # 변환 도구 (실행 환경과 분리)
    .tools-venv/bin/python scripts/build_animated.py          # 전체 · 이미 만든 것은 건너뜀
    ```
    - 게임 파일은 이 컴퓨터에 설치된 것만 읽고, 꺼낸 파일과 결과물은 저장소 · 제출물에 넣지 않습니다(`.gitignore`).
- **조건 탐색 결과:** 챔피언 로딩 화면 일러스트 카드로 보여 줍니다.
- **스킬 영상:** 질의응답에서 스킬을 물으면("궁극기는 어떤 효과야?", "Q랑 W 차이", "혼령 질주는?") 답변 아래에 그 스킬의 공식 영상을 보여 줍니다(최대 2개, 소리 없이 반복).
  - 칸 이름(패시브 · Q · W · E · R · 궁극기 · 궁)과 스킬 이름으로 알아봅니다(`domain.asked_skills`).
  - 영상은 롤 공식 홈페이지의 챔피언 소개 영상을 그 자리에서 재생하며, 저장하지 않습니다.
- **챔피언 선택 대사:** 롤 클라이언트처럼 챔피언을 고르면 배너가 나올 때 그 챔피언의 선택 대사(한국어)를 한 번 재생합니다(`web/champion_voice.js`).
  - 같은 챔피언이면 질의응답 · 플레이 가이드 · 상대 가이드 · 패치 리포트 · 스토리 가이드를 옮겨도 다시 재생하지 않습니다.
  - 배너 오른쪽 위 **▶ 대사**로 다시 듣고, **🔊/🔇**로 자동 재생을 끄고 켭니다(브라우저에 기억).
  - 브라우저가 자동 재생을 막으면 ▶ 대사 버튼이 빛나고, 눌러서 들을 수 있습니다.

### 웹 최적화

| 항목 | 이전 | 이후 |
|---|---|---|
| 3D 모델 (징크스) | CommunityDragon OBJ + PNG 2.7MB, 실측 52.9초 | 이 서버의 경량 모델(.bin) + WebP 0.25MB, 약 0.01초 |
| 웹 API 챔피언 목록 | 162KB | 9KB (3D 정보 분리 + gzip) |
| 웹 스크립트 app.js | 17KB | 6KB (gzip) |
| 사이드바 색인 건수 조회 (화면을 다시 그릴 때마다) | 49ms (DB를 매번 새로 엶) | 0.8ms (DB 연결 재사용) |
| Streamlit 사용 통계 전송 | 켜짐 (외부 요청) | 꺼짐 |
| 챔피언 아이콘 173개 | Data Dragon 120px PNG 4.75MB | 96px WebP 0.41MB (`scripts/build_icons.py`) |
| 웹 화면 첫 로딩 / 챔피언을 고른 뒤 | 1.6MB / 4.2MB | 0.52MB / 1.08MB |
| 웹 화면 글꼴 (구글 폰트) | 본문 IBM Plex Sans KR 3굵기 + 명조 2굵기, 248KB | 본문은 시스템 글꼴, 제목 명조 1굵기만, 43KB |
| Streamlit 글꼴 (구글 폰트) | 본문 Noto Sans KR 3굵기 + 명조 3굵기 + Cinzel 2굵기, 932KB | 본문은 시스템 글꼴, 명조 2굵기 · Cinzel 1굵기, 385KB |
| Streamlit 메뉴 이동 시 배너(3D 모델) | 메뉴마다 iframe을 새로 만들어 three.js · 모델 7개 파일을 다시 받고 WebGL 재시작 | 배너를 그대로 유지 (메뉴 6번 이동에 추가 요청 0) |
| 웹 정적 자산 캐시 | 브라우저 기본 | 모델 · 아이콘 · 음성 7일 캐시, 화면 파일은 매번 확인(304) |

- **경량 모델(`assets3d.py`):**
  - OBJ 텍스트를 양자화한 바이너리로 바꿉니다. 원본의 약 8%이고, 위치 오차는 키 228 기준 0.002입니다.
  - 텍스처는 WebP(최대 1024px)로 바꿉니다.
  - 결과는 `static/models/`에 저장하고, Streamlit 정적 파일 경로(`/app/static`)로 줍니다. 웹 서버도 같은 경로를 씁니다.
- **아직 변환하지 않은 챔피언:** 처음 고를 때는 CommunityDragon 원본을 보여 주고, 백그라운드에서 변환합니다. 다음부터는 빠르게 뜹니다.
  - 모두 미리 만들려면 `python scripts/build_models.py --cache`를 실행합니다. CommunityDragon이 느리면 오래 걸립니다.

## 실행 방법

```bash
# 1) 설치 (Python 3.10+)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2) 설정
cp .env.example .env              # GMS_KEY, WIKI_CONTACT(영문 이메일)를 채운다

# 3) 데이터 준비 · 색인
python scripts/build_items.py     # 챔피언 · 아이템 · 룬 · 패치 목록 → data/ (새 패치가 나오면 다시 실행)
python scripts/index_items.py     # 챔피언 메타데이터 색인 (RAG 1)
python scripts/prefetch_docs.py   # (선택) 자주 쓰는 문서 미리 모으기 — 첫 질문 대기 단축, 전체 약 40분
python scripts/build_voices.py    # (선택) 챔피언 선택 대사(한국어 음성) 받기 — 약 4분 · 8MB
python scripts/build_icons.py     # (선택) 작은 챔피언 아이콘(WebP) 만들기 — 약 3분, 화면 데이터 절약
python scripts/build_models.py    # (선택) 챔피언 3D 모델 위치 → data/models.json
python scripts/build_models.py --cache   # (선택) 경량 3D 모델을 미리 만들기 → static/models/

# 4-a) Streamlit 화면
streamlit run app.py

# 4-b) 심화 F2013: HTML/CSS/JS 화면 + API 서버
uvicorn server:app --reload       # http://127.0.0.1:8000
```

외부 문서(RAG 2)는 미리 모으지 않습니다. 질문할 때 필요한 문서를 수집해 색인합니다.
처음 묻는 내용은 수집 때문에 몇 초가 더 걸립니다(실측 2~6초). 같은 내용을 다시 물으면 수집을 건너뜁니다.

## 기능

| 번호 | 기능 | 구현 위치 |
|---|---|---|
| F2001 | 챔피언 173명 로드 → 1명을 하나의 색인 텍스트로 구성 (이름 · 칭호 · 역할 · 지역 · 난이도 · 사거리 · 능력치 · 스킬 · 배경 요약 · 공식 플레이 / 상대 팁) | `ragapp/domain.py` `item_text()` |
| F2002 | `champion_meta` 컬렉션에 색인. 청크 ID = 챔피언 ID라서 다시 색인해도 173건 그대로 | `ragapp/store.py`, `scripts/index_items.py` |
| F2003 | 프롬프트 1(챔피언 전문가 역할)로 `[{"source", "query"}]`를 추출. 출처는 유니버스 · 패치 노트 · 위키백과. 챔피언 자체 문서(유니버스 배경 이야기)는 항상 포함 | `ragapp/prompts.py`, `collector.py` |
| F2004 | 출처별 검색 → 프롬프트 2로 후보 선별 → 본문 · 원문 URL 수집. 패치 노트는 해당 챔피언 구역만 떼어 냄 | `ragapp/collector.py`, `ragapp/sources/` |
| F2005 | `champion_docs` 컬렉션에 청킹 색인. 청크 ID = `챔피언ID:문서ID:순번`. 크기 · 중복은 `.env`에서 설정 | `ragapp/store.py` |
| F2006 | 챔피언 정보 청크는 항상 포함하고, 문서 청크는 챔피언 ID 필터 + Top-k로 검색. 질문에 이름이 나온 아이템 · 룬도 추가. 병합 후 ID · 본문 기준으로 중복 제거 | `ragapp/rag.py` `retrieve` |
| F2007 | LangGraph `retrieve → generate`. 근거만 사용하고, 근거가 없으면 "문서에서 확인되지 않습니다"라고 답함. 근거마다 출처 유형 6종(챔피언 정보 · 아이템 · 룬 · 유니버스 · 패치 노트 · 위키백과) 표시 | `ragapp/rag.py` |
| F2008 | 답변의 `[근거 N]`만 골라 출처 유형 · 제목 · 원문 링크로 표시. 인용이 없으면 안내 | `rag.cited_sources()`, `app.py`, `web/` |
| F2009 | 챔피언을 고르고 채팅으로 질의응답. 대화 기록은 챔피언별로 따로 저장 | `app.py`, `web/app.js` |
| F2010 | 도메인 특화 기능 4개, 모두 근거와 함께 제시: **플레이 가이드**(스킬 + 공식 플레이 팁으로 운영법), **상대 가이드**(스킬 + 공식 상대 팁으로 상대법), **패치 변화 리포트**(패치별 상향 · 하향 판정), **스토리 가이드**(입문자용 세계관 요약) | `domain.FEATURES`, `app.py` |
| F2011 | 자연어 조건 → 동의어 사전으로 필터(포지션 · 역할 · 지역 · 종족 · 스킬 효과 · AD/AP · CC · 난이도 · 이름)와 남은 말로 나눔 → 필터는 코드가 173명에 직접 적용 → 남은 말(분위기 · 설정)이 있으면 필터 안에서 의미 검색 후 LLM이 선별, 결과는 다시 필터로 검사 → 카드를 누르면 그 챔피언 대화로 이동 | `domain.parse_condition()`, `features.explore()` |
| F2012 | 수집 · 생성 진행 상태, 키 누락 · 색인 없음 안내, 수집 실패 시 이미 색인된 문서로 답변. 게임은 위험 도메인이 아니라 면책 문구 대신 Riot 고지를 표시 | `app.py`, `web/` |
| **F2013** | HTML · CSS · JS 화면을 서버와 분리. 요청 · 응답 형식은 pydantic 모델로 정의. 질문 · 답변 · 근거 표시, 챔피언 아이콘 그리드, 스플래시 배너와 **챔피언 3D 모델**, 패치 수치 변화(이전 ⇒ 이후) 시각화, 다크 · 라이트 · 모바일 대응 | `server.py`, `web/` |

### 비기능 요구사항

| 번호 | 처리 |
|---|---|
| NF2001 | 실측 응답 시간: 수집 2~6초, 생성 1~2초. 두 번째 질문부터는 수집을 건너뜁니다. 처리 중에는 진행 상태를 표시합니다. |
| NF2002 | `data/collect_cache.json`에 챔피언별 (출처, 검색어)와 문서를 기록합니다. |
| NF2003 | 키는 `.env`(환경변수)에서만 읽습니다. `.env`는 `.gitignore`에 들어 있습니다. |
| NF2004 | 화면에는 안내 문구만 보입니다. 오류 상세는 서버 로그에만 남깁니다. 프롬프트와 청크 본문은 API 응답에 넣지 않습니다. |
| NF2005 | 데이터 준비(`domain`, `sources/`), 수집(`collector`), 색인 · 검색(`store`), 생성(`rag`, `prompts`), 서비스(`features`), UI(`app.py`, `server.py`, `web/`)를 모듈로 나눴습니다. |
| NF2006 | 모든 외부 호출은 `ragapp/http.py`를 거칩니다. User-Agent에 연락처를 넣고, 호스트마다 호출 간격을 두며, 429와 5xx 응답은 재시도합니다. |
| NF2007 | [`data/SOURCES.md`](data/SOURCES.md)에 기록했습니다. Riot 고지 문구를 화면에 표시합니다. |

## 구조

```
lol_lab/
├── app.py                 Streamlit 화면
├── ui_theme.py            Streamlit 화면 꾸미기 (LoL 테마 · 배너 · 카드)
├── assets3d.py            3D 모델 경량화 · 캐시 (static/models/) · 아이콘 · 선택 대사 경로
├── champion_picker.py     챔피언 검색 드롭다운 (한글 입력 · 줄임말 · 역할 필터) · 첫 화면 아이콘 묶음
├── .streamlit/config.toml Streamlit 색 테마
├── server.py              F2013 API 서버 (FastAPI)
├── web/                   F2013 화면 (index.html · style.css · app.js) + 두 화면이 함께 쓰는 champion3d.js · champion_search.js · champion_voice.js
├── ragapp/
│   ├── config.py          설정 (.env)
│   ├── domain.py          LoL 도메인: 챔피언 · 아이템 · 룬 로드, 색인 텍스트, 이름 매칭, 조건 필터, 특화 기능, 고지
│   ├── http.py            외부 호출 공통 규칙 (예절)
│   ├── sources/           외부 문서 출처: universe.py · patchnotes.py · wikipedia.py
│   ├── collector.py       프롬프트 1 · 2, 출처별 검색, 수집 캐시
│   ├── store.py           Chroma 두 컬렉션, 청킹
│   ├── prompts.py         프롬프트 세 개 + 조건 탐색 두 개
│   ├── rag.py             LangGraph retrieve → generate, 근거 번호
│   ├── features.py        화면이 함께 쓰는 서비스 함수
│   └── llm.py             GMS LLM · 임베딩
├── scripts/
│   ├── build_items.py     Data Dragon(챔피언 · 아이템 · 룬) · 유니버스 · 패치 목록 → data/
│   ├── index_items.py     메타데이터 색인 (--show 이름 : 색인 텍스트 확인)
│   ├── prefetch_docs.py   배경 이야기 · 최근 패치 노트 · 출신 지역 문서 미리 모으기 (LLM 없이)
│   ├── build_voices.py    챔피언 선택 대사(.ogg) 받기 → static/voices/
│   ├── build_icons.py     작은 챔피언 아이콘(WebP) 만들기 → static/icons/
│   ├── compare_rag.py     F2015 RAG 사용 전후 비교 → docs/rag_compare_results.json
│   ├── compare_mmr.py     F2014 유사도 검색 vs MMR 비교 → docs/mmr_compare_results.json
│   ├── verify.py          4장 확인 항목 실행 → docs/verify_results.json
│   ├── compare_models.py  GMS 답변 모델 비교 → docs/model_compare_results.json
│   ├── build_models.py    챔피언 3D 모델 위치 (CommunityDragon) → data/models.json
│   ├── build_animated.py  설치된 게임에서 무기를 든 대기 동작 모델(.glb) 만들기 (선택)
│   └── show_graph.py      LangGraph 구조 출력
├── data/                  champions.json · items.json · runes.json · patches.json · models.json · SOURCES.md
└── docs/                  요구사항 정의서 · RAG 파이프라인 설계문서 · 검증 결과 · 심화 비교 문서 · screenshots/
```

## 데이터 준비와 색인

1. `build_items.py`가 네 파일을 만듭니다.
   - `data/champions.json`: Data Dragon(ko_KR)에서 챔피언 정보와 공식 팁을, 유니버스 검색 인덱스에서 출신 지역을 받아 만듭니다.
   - `data/items.json`, `data/runes.json`: 소환사의 협곡에서 살 수 있는 아이템과 룬입니다.
   - `data/patches.json`: 패치 노트 목록을 받아, 패치마다 바뀐 챔피언 · 아이템을 기록합니다.
2. `index_items.py`가 챔피언 1명을 텍스트 1개로 만들어 `champion_meta`에 넣습니다. 조건 탐색용 필드(역할 · 지역 · 사거리 · 난이도)도 메타데이터로 함께 저장합니다.
3. 질문할 때 (`collector.py`):
   - 그 챔피언의 유니버스 배경 이야기를 항상 수집합니다.
   - 프롬프트 1이 어느 출처에서 무엇을 찾을지 정합니다.
   - 출처별로 후보를 검색합니다.
   - 프롬프트 2가 후보를 선별합니다.
   - 선별한 문서의 본문을 받아 청킹하고 `champion_docs`에 색인합니다.

## 출처와 이용 조건

| 데이터 | 출처 | 이용 조건 |
|---|---|---|
| 챔피언 · 아이템 · 룬 정보, 아이콘 | Riot Data Dragon | Riot Games "Legal Jibber Jabber" 정책 — 비상업적 팬 프로젝트로만 사용 |
| 배경 이야기 · 지역 문서 | LoL 유니버스 | 같은 Riot 정책 |
| 패치 노트 (챔피언 · 아이템 변경) | 리그 오브 레전드 공식 홈페이지 (robots.txt 전체 허용) | 같은 Riot 정책 |
| 포지션 · AD/AP · 평가 | Meraki Analytics lolstaticdata | MIT 라이선스 (원 데이터는 Riot 정책) |
| 게임 밖 배경 (아케인 · 대회 등) | 한국어 위키백과 | CC BY-SA 4.0 · User-Agent에 연락처 |
| 3D 모델 · 텍스처 · 선택 대사 (화면 장식) | CommunityDragon · 설치된 게임 파일 | Riot 정책 — 이 컴퓨터에서만 변환해 쓰고 재배포하지 않음(`static/`은 `.gitignore`) |
| 스킬 시연 영상 (화면 장식) | 공식 홈페이지 챔피언 소개 영상 | Riot 정책 — 저장하지 않고 브라우저가 그 자리에서 재생 |

- 근거로 쓴 문서는 답변마다 원문 링크를 함께 표시합니다.
- 추천 빌드 · 승률 같은 통계 사이트(OP.GG 등) 정보는 이용약관상 수집하지 않습니다.

자세한 내용은 [`data/SOURCES.md`](data/SOURCES.md)에 있습니다.

> Rift Lab은 Riot Games의 보증을 받지 않았으며, Riot Games 또는 Riot Games 자산의 제작 · 관리에 공식적으로 관여한 사람의 견해나 의견을 반영하지 않습니다. League of Legends 및 Riot Games는 Riot Games, Inc.의 상표 또는 등록 상표입니다.

## 문서

- [요구사항 정의서](docs/요구사항정의서.md)
- [RAG 파이프라인 설계문서](docs/RAG_파이프라인_설계문서.md)
- [검증 결과](docs/검증_결과.md) — 4장 확인 항목별 실행 결과 · 요구사항 대조표 · 테스트 결과표 · 셀프 체크리스트 · 제출 전 점검 (`python scripts/verify.py`로 다시 실행)
- [RAG 사용 전후 비교 (F2015)](docs/RAG_전후_비교.md)
- [유사도 검색 vs MMR (F2014)](docs/MMR_비교.md)
- [답변 모델 비교 (GMS 크레딧 대비 품질)](docs/모델_비교.md)
