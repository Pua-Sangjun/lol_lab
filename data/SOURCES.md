# 데이터 · 문서 출처와 이용 조건 (NF2007)

| 데이터 | 출처 | 쓰는 곳 | 이용 조건 |
|---|---|---|---|
| 챔피언 메타데이터: 이름 · 칭호 · 역할 · 난이도 · 능력치 · 스킬 · 짧은 배경 · 공식 플레이 / 상대 팁 · 아이콘 | [Riot Data Dragon](https://developer.riotgames.com/docs/lol#data-dragon) `ko_KR/championFull.json` | `data/champions.json` → `champion_meta` 컬렉션 | Riot Games 정책 (아래) |
| 챔피언 포지션(탑 · 정글 · 미드 · 원딜 · 서폿) · 피해 유형(AD/AP) · 평가(군중 제어 · 기동성 · 내구도 등) | [Meraki Analytics lolstaticdata](https://github.com/meraki-analytics/lolstaticdata) `champions.json` | `data/champions.json` (조건 탐색 필터 · 색인 텍스트) | MIT 라이선스 (원 데이터는 Riot Games 정책) |
| 아이템(소환사의 협곡 구매 가능 225개) · 룬(62개) | Data Dragon `ko_KR/item.json` · `runesReforged.json` | `data/items.json` · `data/runes.json` (질문에 이름이 나오면 근거로 사용) | Riot Games 정책 (아래) |
| 출신 지역, 챔피언 배경 이야기, 지역 문서 | [LoL 유니버스](https://universe.leagueoflegends.com/ko_KR/) | `champion_docs` 컬렉션 (질문할 때 수집) | Riot Games 정책 (아래) |
| 패치마다 바뀐 챔피언 · 아이템 목록, 챔피언 · 아이템별 변경 사항 | [LoL 패치 노트](https://www.leagueoflegends.com/ko-kr/news/tags/patch-notes/) (robots.txt 전체 허용) | `data/patches.json`, `champion_docs` 컬렉션 | Riot Games 정책 (아래) |
| 챔피언 3D 모델(기본 스킨 · 기본 자세)과 텍스처 — 화면 장식용, RAG 근거로는 쓰지 않음 | [CommunityDragon](https://www.communitydragon.org/) (게임 파일을 풀어 공개하는 커뮤니티 프로젝트) `skin0.bin.json` · `*.obj` · `*_tx_cm.png` | `data/models.json`(파일 위치). 한 번 받은 모델은 경량 형식으로 바꿔 `static/models/`에 캐시(재배포하지 않음, `.gitignore`) | Riot Games 정책 (아래). CommunityDragon도 같은 정책을 따름 |
| 챔피언 선택 대사(한국어 음성) — 화면 장식용, RAG 근거로는 쓰지 않음 | [CommunityDragon](https://www.communitydragon.org/) 게임 클라이언트 데이터 `ko_kr/v1/champion-choose-vo/<챔피언 번호>.ogg` (번호는 Data Dragon `champion.json`의 key) | `scripts/build_voices.py`가 `static/voices/`에 저장(재배포하지 않음, `.gitignore`) | Riot Games 정책 (아래) |
| 스킬 시연 영상 — 화면 장식용, RAG 근거로는 쓰지 않음 | 롤 공식 홈페이지 챔피언 소개 페이지가 쓰는 영상 `d28xe8vt774jo5.cloudfront.net/champion-abilities/<번호4자리>/ability_<번호>_<P·Q·W·E·R>1.mp4 · .webm` | 저장하지 않고 사용자 브라우저가 그 자리에서 재생 | Riot Games 정책 (아래) |
| 움직이는 3D 모델(뼈대 · 대기 동작) — 화면 장식용 | 이 컴퓨터에 설치된 League of Legends의 챔피언 묶음 파일(`Champions/*.wad.client`)에서 기본 스킨의 `.skn` · `.skl` · 대기 `.anm`만 읽음 (`scripts/build_animated.py`) | `static/models/*.glb` (재배포하지 않음, `.gitignore`) | Riot Games 정책 (아래). Riot 업데이트 서버(CDN)에서 직접 받지 않고, 사용자가 공식 클라이언트로 설치한 파일만 읽음 |
| 게임 밖 배경 문서 | [한국어 위키백과](https://ko.wikipedia.org/) API | `champion_docs` 컬렉션 | **CC BY-SA 4.0**: 출처를 표시하고, 변경한 경우 같은 조건으로 공유해야 함 |

## Riot Games 콘텐츠 이용 조건

Riot Games의 ["Legal Jibber Jabber"](https://www.riotgames.com/en/legal) 정책은 **비상업적 팬 프로젝트**에 한해 게임 데이터 · 이미지 · 글의 사용을 허용합니다. 이 프로젝트는 그 범위 안에서만 씁니다.

- **비상업적 사용:** 교육 과제이며 수익을 내지 않습니다.
- **고지 문구:** 정책이 요구하는 문구를 두 화면(Streamlit, 웹) 하단과 README에 표시합니다.
  > Rift Lab은 Riot Games의 보증을 받지 않았으며, Riot Games 또는 Riot Games 자산의 제작 · 관리에 공식적으로 관여한 사람의 견해나 의견을 반영하지 않습니다. League of Legends 및 Riot Games는 Riot Games, Inc.의 상표 또는 등록 상표입니다.
- **출처 표시:** 모든 근거에 원문 링크(유니버스 · 패치 노트 · 챔피언 페이지)를 표시합니다.
- **재배포하지 않음:** 수집한 본문(`chroma/`, `data/collect_cache.json`)은 저장소와 제출물에 넣지 않습니다(`.gitignore`).

## 호출 예절 (NF2006, `ragapp/http.py`)

- **User-Agent:** `RiftLab/0.3 (연락처) python-requests`. 연락처는 `.env`의 `WIKI_CONTACT`입니다.
- **호출 간격:** 같은 호스트에는 최소 1초 간격을 둡니다. 위키백과는 연락처가 없으면 6.5초입니다(분당 10회 한도).
- **재시도:** 429, 5xx, 네트워크 오류는 `Retry-After` 또는 지수 백오프로 최대 4번 다시 시도합니다.
- **캐시:** 이미 수집한 (출처, 검색어)와 문서는 다시 받지 않습니다(NF2002).

## 수집 기준 (`scripts/build_items.py`)

- Data Dragon의 최신 버전에서 챔피언 전원(173명)을 받습니다. 받은 버전은 `champions.json`의 `ddragon_version`에 기록합니다.
- 패치 노트 목록 페이지에 있는 패치(18개, 26.4 ~ 26.21)마다 바뀐 챔피언 · 아이템을 기록합니다.
- 아이템은 이름이 같은 변형(아레나 · 오른 강화 등)을 하나만 남깁니다(251 → 225개).

## 쓰지 않은 출처

- **OP.GG 등 통계 사이트:** 이용약관상 무단 수집이 금지되어 있어 쓰지 않습니다.
- **LoL 커뮤니티 위키(Fandom) 추천 빌드:** 2019년에 없어진 맵 기준의 빌드가 남아 있을 만큼 오래되어 쓰지 않습니다.
- 새 패치가 나오면 이 스크립트를 다시 실행합니다.
