"""도메인(리그 오브 레전드 챔피언)에 묶인 부분을 모두 여기에 모은다. (NF2005 — 데이터 준비 영역)

다른 도메인으로 바꿀 때는 이 파일, ragapp/sources/, data/ 만 바꾸면 된다.
    - 항목 로드와 색인 텍스트 구성                (F2001)
    - 화면 표시 이름, 출처 종류 이름
    - 프롬프트에 들어가는 역할 · 도메인 문구      (F2003 · F2007)
    - 도메인 특화 기능 정의                        (F2010)
    - 면책 · 고지 안내                             (F2012 · NF2007)
"""

import json
import re
from functools import lru_cache

from .config import settings

DOMAIN = "챔피언"
SERVICE_NAME = "Rift Lab"
ROLE = "리그 오브 레전드 챔피언 전문가"   # 프롬프트 1 · 2 · 3의 전문가 역할

# 게임 정보는 판단이 위험한 도메인이 아니므로 면책 안내는 두지 않는다. (건강 · 금융이라면 문구를 넣는다)
DISCLAIMER: str | None = None

# Riot Games "Legal Jibber Jabber" 정책이 팬 프로젝트에 요구하는 고지 (NF2007)
NOTICE = (
    "Rift Lab은 Riot Games의 보증을 받지 않았으며, Riot Games 또는 Riot Games 자산의 제작 · 관리에 "
    "공식적으로 관여한 사람의 견해나 의견을 반영하지 않습니다. League of Legends 및 Riot Games는 "
    "Riot Games, Inc.의 상표 또는 등록 상표입니다."
)

SOURCE_KINDS = {
    "meta": "챔피언 정보",
    "item": "아이템",
    "rune": "룬",
    "universe": "유니버스",
    "patch": "패치 노트",
    "wiki": "위키백과",
}

# 공식 근거가 없어 지어내지 않도록 프롬프트 3에 넣는 범위 안내
OUT_OF_SCOPE = (
    "추천 빌드(아이템 순서) · 스킬 선마 순서 · 추천 룬 세팅 · 챔피언 상성 승률은 공식 자료가 없는 통계 정보다. "
    "[문서]에 그 내용이 없으면 직접 추천하지 말고 '공식 자료로 확인되지 않아 추천하지 않습니다'라고 밝힌 뒤, "
    "[문서]에 있는 스킬 · 공식 팁 · 아이템 효과 같은 사실만 안내한다."
)

# 근거 없이 답하면 틀리기 쉬운 대표 질문 (요구사항 2.1 · README에 기록)
SAMPLE_QUESTIONS = [
    "최근 패치에서 이 챔피언은 무엇이 바뀌었어?",
    "이 챔피언을 상대할 때 뭘 조심해야 해?",
    "궁극기는 어떤 효과야?",
    "이 챔피언은 어디 출신이고, 스토리상 누구와 얽혀 있어?",
]

# 도메인 특화 기능 (F2010). 둘 다 수집 · 색인된 문서만 근거로 쓴다.
FEATURES = {
    "patch": {
        "label": "패치 변화 리포트",
        "question": "최근 패치 노트에서 이 챔피언이 어떻게 바뀌었는지 패치별로 정리",
        "instruction": (
            "패치 변화 리포트를 쓴다. [문서]에 있는 패치 노트만 패치 버전별로 최신순 정리한다(문서에 없는 패치는 쓰지 않는다).\n"
            "패치마다 '### 26.20 패치 — 하향'처럼 버전과 판정(상향 / 하향 / 조정 중 하나)을 소제목으로 쓰고,\n"
            "그 아래 바뀐 항목을 '이전 ⇒ 이후' 형식의 목록으로 쓰되, 항목 끝에 그 변화가 챔피언에게 이로우면 (강화), 불리하면 (약화)를 붙인다\n"
            "(체력 · 공격력 · 피해량 · 방어력 감소, 재사용 대기시간 · 소모 자원 증가는 약화). 마지막에 변경 이유를 한 문장으로 요약한다.\n"
            "패치 노트 근거가 하나도 없으면 "
            "'최근 패치 노트에서 이 챔피언의 변경 사항이 확인되지 않습니다'라고만 답한다."
        ),
    },
    "play": {
        "label": "플레이 가이드",
        "question": "이 챔피언을 플레이하는 법: 스킬 활용, 공식 플레이 팁, 운영할 때 알아 둘 점",
        "instruction": (
            "이 챔피언을 처음 하는 사람을 위한 플레이 가이드를 쓴다. 소제목은 아래 세 줄을 그대로 쓴다.\n"
            "### 스킬 이해하기\n### 공식 플레이 팁\n### 운영할 때 알아 둘 점\n"
            "첫째에는 패시브 · Q · W · E · R을 한 줄씩, 어떤 상황에 쓰는지 쓴다. "
            "둘째에는 챔피언 정보의 '공식 플레이 팁'을 풀어서 쓴다. "
            "셋째에는 역할 · 사거리 · 능력치와 최근 패치 변화에서 확인되는 것만 쓴다.\n"
            "공식 플레이 팁이 없는 챔피언이면 그 사실을 밝히고 스킬 설명으로만 쓴다."
        ),
    },
    "counter": {
        "label": "상대 가이드",
        "question": "이 챔피언을 상대하는 법: 약점, 조심해야 할 스킬, 공식 상대 팁",
        "instruction": (
            "이 챔피언을 상대하는 사람을 위한 가이드를 쓴다. 소제목은 아래 세 줄을 그대로 쓴다.\n"
            "### 조심해야 할 스킬\n### 공식 상대 팁\n### 노릴 만한 약점\n"
            "첫째에는 위협적인 스킬과 이유를 쓴다. 둘째에는 챔피언 정보의 '공식 상대 팁'을 풀어서 쓴다"
            "('공식 플레이 팁'은 이 챔피언을 하는 사람용이라 쓰지 않는다). "
            "셋째에는 스킬 설명 · 능력치 · 공식 상대 팁에서 확인되는 것만 쓴다.\n"
            "공식 상대 팁이 없는 챔피언이면 그 사실을 밝히고 스킬 설명으로만 쓴다. 특정 챔피언과의 상성 승률은 쓰지 않는다."
        ),
    },
    "story": {
        "label": "스토리 가이드",
        "question": "이 챔피언의 배경 이야기, 출신 지역, 스토리상 관련 챔피언",
        "instruction": (
            "게임을 막 시작한 사람을 위한 스토리 가이드를 쓴다. 아래 세 소제목으로 나눠 각 2~4문장으로 쓴다.\n"
            "### 어떤 인물인가\n### 출신 지역과 세계관 속 위치\n### 함께 알면 좋은 챔피언\n"
            "문서에 없는 설정은 지어내지 않는다."
        ),
    },
}


def patch_order(version: str) -> tuple[int, ...]:
    """'26.20' → (26, 20). 문자열로 비교하면 26.10이 26.9보다 앞서는 문제가 생겨 숫자로 비교한다."""
    return tuple(int(n) for n in version.split(".") if n.isdigit())


def answer_note() -> str:
    """답변 생성 프롬프트에 넣는 도메인 참고 사항. LLM이 '최근 패치'를 잘못 판단하지 않게 최신 패치를 알려 준다."""
    from .sources import patchnotes  # 순환 import 방지

    versions = [p["version"] for p in patchnotes.patch_index()]
    if not versions:
        return ""
    latest = max(versions, key=patch_order)
    return (f"현재 최신 패치는 {latest}이다. 패치 버전은 마침표 뒤 숫자를 정수로 비교한다 "
            f"(예: 26.20은 26.10보다 최신). '최근 패치'를 물으면 [문서]에 있는 패치 중 가장 최신 버전부터 답한다.")


_VERDICT_HEAD = re.compile(r"^(#{2,4}\s*\d+\.\d+\s*패치)(.*)$")


def fix_patch_verdicts(report: str) -> str:
    """패치 리포트의 판정을 코드로 정한다. LLM은 항목마다 (강화)/(약화)만 표시하고,
    소제목의 상향 · 하향 · 조정은 그 표시로 정한다(LLM에 판정까지 맡기면 '모두 약화'인데도 '조정'이라고 쓰곤 했다).
    근거 없이 소제목만 쓴 패치('… 확인되지 않습니다')는 지운다."""
    sections, current = [], None
    for line in report.splitlines():
        head = _VERDICT_HEAD.match(line.strip())
        if head:
            current = {"head": head.group(1), "rest": head.group(2), "lines": []}
            sections.append(current)
        elif current is not None:
            current["lines"].append(line)
        else:
            sections.append({"head": None, "lines": [line]})
    out = []
    for sec in sections:
        if sec["head"] is None:
            out += sec["lines"]
            continue
        body = "\n".join(sec["lines"])
        if "확인되지 않" in sec["rest"] and "⇒" not in body and "→" not in body:
            continue
        up, down = body.count("(강화)"), body.count("(약화)")
        cite = " ".join(re.findall(r"\[근거[^\]]*\]", sec["rest"]))
        verdict = "상향" if up and not down else "하향" if down and not up else "조정" if up or down else None
        if verdict:
            out.append(f"{sec['head']} — {verdict}" + (f" {cite}" if cite else ""))
        else:
            out.append(sec["head"] + sec["rest"])
        out += sec["lines"]
    return "\n".join(out)


# ── 공식 스킬 영상 (질의응답에서 스킬을 물으면 답변 아래에 보여 준다) ─────────────
# 롤 공식 홈페이지 챔피언 소개 페이지가 쓰는 영상. 파일 이름 = 챔피언 번호 4자리 + 칸(P · Q · W · E · R)
ABILITY_VIDEO = "https://d28xe8vt774jo5.cloudfront.net/champion-abilities/{key:04d}/ability_{key:04d}_{slot}1.{ext}"
SLOT_LABEL = {"P": "패시브", "Q": "Q", "W": "W", "E": "E", "R": "R (궁극기)"}
_SLOT_WORDS = {
    "P": r"패시브|기본\s*지속\s*효과|지속\s*효과",
    "R": r"궁극기|궁(?=[은는을이가의도]|\s|$)|(?<![A-Za-z])[Rr](?![A-Za-z])|알\s*스킬",
    "Q": r"(?<![A-Za-z])[Qq](?![A-Za-z])|큐\s*스킬",
    "W": r"(?<![A-Za-z])[Ww](?![A-Za-z])|더블유",
    "E": r"(?<![A-Za-z])[Ee](?![A-Za-z])",
}


def asked_skills(item: dict, question: str) -> list[str]:
    """질문이 묻는 스킬 칸(P · Q · W · E · R). 칸 이름('궁극기' · 'Q')이나 스킬 이름('혼령 질주')으로 찾는다."""
    slots = [slot for slot, words in _SLOT_WORDS.items() if re.search(words, question)]
    names = [("P", item["passive"]["name"])] + [(s["key"], s["name"]) for s in item["skills"]]
    slots += [slot for slot, name in names if name and name.replace(" ", "") in question.replace(" ", "")]
    return [s for s in ("P", "Q", "W", "E", "R") if s in slots]


def skill_videos(item: dict, question: str, limit: int = 2) -> list[dict]:
    """질문이 묻는 스킬의 공식 영상. 스킬을 묻지 않았거나 챔피언 번호가 없으면 빈 목록."""
    if not item.get("key"):
        return []
    names = {"P": item["passive"]["name"], **{s["key"]: s["name"] for s in item["skills"]}}
    return [{
        "slot": slot,
        "label": f"{SLOT_LABEL[slot]} — {names.get(slot, '')}",
        "mp4": ABILITY_VIDEO.format(key=item["key"], slot=slot, ext="mp4"),
        "webm": ABILITY_VIDEO.format(key=item["key"], slot=slot, ext="webm"),
    } for slot in asked_skills(item, question)[:limit]]


def latest_patch_champions() -> tuple[str, list[str]]:
    """최신 패치 버전과 그 패치에서 바뀐 챔피언 ID 목록(가나다순). 첫 화면에서 바로 고를 수 있게 보여 준다."""
    from .sources import patchnotes  # 순환 import 방지

    patches = patchnotes.patch_index()
    if not patches:
        return "", []
    latest = max(patches, key=lambda p: patch_order(p["version"]))
    by_name = {it["name"]: i for i, it in items_by_id().items()}
    ids = sorted({by_name[n] for n in latest["champions"].values() if n in by_name}, key=lambda i: items_by_id()[i]["name"])
    return latest["version"], ids


def feature_queries(task: str, item: dict) -> list[dict]:
    """특화 기능이 프롬프트 1과 상관없이 꼭 찾아야 하는 (출처, 검색어)."""
    if task == "patch":
        return [{"source": "patch", "query": "최근 패치"}]
    if task in ("play", "counter"):
        return [{"source": "patch", "query": "최근 패치"}]
    if task == "story" and item["region"] != "무소속":
        return [{"source": "universe", "query": item["region"]}]
    return []


@lru_cache(maxsize=1)
def load_items() -> list[dict]:
    """항목 메타데이터를 읽는다. (scripts/build_items.py 로 만든 data/champions.json)"""
    path = settings.data_dir / "champions.json"
    if not path.exists():
        return []
    return json.loads(path.read_text())["champions"]


def items_by_id() -> dict[str, dict]:
    return {item["id"]: item for item in load_items()}


def item_label(item: dict) -> str:
    return f"{item['name']} — {item['title']}"


def item_text(item: dict) -> str:
    """챔피언 1명 → 색인 텍스트 1개. 사용자가 무엇으로 챔피언을 찾을지(역할 · 지역 · 난이도 · 사거리 · 스킬)를 기준으로 고른다. (F2001)"""
    stats = item["stats"]
    lines = [
        f"이름: {item['name']} ({item['id']})",
        f"칭호: {item['title']}",
        f"역할: {', '.join(item['roles'])}",
        f"출신 지역: {item['region']}",
        f"난이도: {difficulty_text(item['difficulty'])}",
        f"공격 방식: {item['range_type']} (사거리 {item['attack_range']})",
        f"주 포지션: {', '.join(item.get('positions', [])) or '정보 없음'}",
        f"피해 유형: {item.get('damage_type') or '정보 없음'}",
        f"종족: {', '.join(item.get('races', [])) or '정보 없음'}",
        "평가(1~3): " + ", ".join(f"{k} {v}" for k, v in item.get("ratings", {}).items() if v),
        f"스킬 효과: {', '.join(item.get('effects', [])) or '없음'}",
        f"자원: {item['resource'] or '없음'}",
        f"기본 능력치: 체력 {stats['hp']}, 공격력 {stats['attackdamage']}, 방어력 {stats['armor']}, "
        f"마법 저항력 {stats['spellblock']}, 이동 속도 {stats['movespeed']}",
        f"기본 지속 효과 - {item['passive']['name']}: {item['passive']['text']}",
        *[f"{s['key']} - {s['name']}: {s['text']}" for s in item["skills"]],
        f"배경 요약: {item['blurb']}",
        "공식 플레이 팁: " + (" / ".join(item["ally_tips"]) or "없음"),
        "공식 상대 팁(이 챔피언을 상대할 때): " + (" / ".join(item["enemy_tips"]) or "없음"),
    ]
    return "\n".join(lines)


# ── 아이템 · 룬 (게임 공통 참고 자료) ─────────────────────────────────
# 아이템 · 룬 이름은 짧은 고유명사라 임베딩 유사도로는 잘 찾지 못한다(실측: '정복자'를 못 찾음).
# 그래서 질문에 이름이 나오면 정확히 매칭해 근거에 넣는다. (챔피언 정보를 ID로 넣는 것과 같은 방식)

@lru_cache(maxsize=1)
def load_refs() -> list[dict]:
    """아이템 · 룬을 같은 모양의 참고 자료로 읽는다. [{id, kind, title, url, text}]"""
    refs = []
    items_path, runes_path = settings.data_dir / "items.json", settings.data_dir / "runes.json"
    if items_path.exists():
        for i in json.loads(items_path.read_text())["items"]:
            lines = [f"아이템: {i['name']} (가격 {i['gold']} 골드)", i["summary"], i["text"]]
            if i["builds_from"]:
                lines.append(f"하위 아이템: {', '.join(i['builds_from'])}")
            if i["builds_into"]:
                lines.append(f"상위 아이템: {', '.join(i['builds_into'])}")
            refs.append({"id": f"item-{i['id']}", "kind": "item", "name": i["name"], "title": i["name"],
                         "url": "https://www.leagueoflegends.com/ko-kr/how-to-play/", "text": "\n".join(l for l in lines if l)})
    if runes_path.exists():
        for r in json.loads(runes_path.read_text())["runes"]:
            refs.append({"id": f"rune-{r['id']}", "kind": "rune", "name": r["name"],
                         "title": f"{r['name']} ({r['tree']} · {r['slot']})",
                         "url": "https://www.leagueoflegends.com/ko-kr/how-to-play/",
                         "text": f"룬: {r['name']}\n계열: {r['tree']} · {r['slot']}\n{r['text']}"})
    return refs


def difficulty_text(level: int) -> str:
    """Data Dragon 난이도는 1~10. 일부 최근 챔피언은 0(정보 없음)으로 온다."""
    if not level:
        return "정보 없음"
    return f"{level}/10 ({'쉬움' if level <= 3 else '보통' if level <= 6 else '어려움'})"


ROLES = ["전사", "탱커", "마법사", "암살자", "원거리 딜러", "서포터"]
POSITIONS = ["탑", "정글", "미드", "원딜", "서폿"]
REGIONS = ["아이오니아", "데마시아", "녹서스", "프렐요드", "자운", "필트오버", "공허", "슈리마", "타곤",
           "빌지워터", "그림자 군도", "밴들 시티", "이쉬탈", "무소속"]
RACES = ["다르킨", "바스타야"]   # 유니버스에 기록된 종족만 (요들 등은 기록이 없다)
EFFECTS = ["기절", "에어본", "속박", "둔화", "침묵", "도발", "매혹", "공포", "끌어당기기", "밀쳐내기",
           "보호막", "아군 보호막", "회복", "아군 회복", "돌진", "은신"]
RATINGS = ["군중 제어", "기동성", "내구도", "피해량", "보조 능력"]

# 조건 탐색: 플레이어가 쓰는 말 → 필터. 긴 표현부터 맞춘다. (LLM 해석은 실행마다 달라져서 규칙으로 한다)
CONDITION_SYNONYMS: list[tuple[str, str, object]] = [
    # (표현, 필터 키, 값)
    ("원거리 딜러", "roles", "원거리 딜러"), ("원딜러", "positions", "원딜"),
    ("힐 주는", "effects", "아군 회복"), ("힐해주는", "effects", "아군 회복"), ("힐러", "effects", "아군 회복"),
    ("아군 회복", "effects", "아군 회복"), ("실드 주는", "effects", "아군 보호막"), ("보호막 주는", "effects", "아군 보호막"),
    ("아군 실드", "effects", "아군 보호막"), ("아군 보호막", "effects", "아군 보호막"),
    ("하드 cc", "min_ratings", {"군중 제어": 3}), ("cc 많은", "min_ratings", {"군중 제어": 3}),
    ("씨씨 많은", "min_ratings", {"군중 제어": 3}), ("군중 제어", "min_ratings", {"군중 제어": 3}),
    ("기동성 좋은", "min_ratings", {"기동성": 3}), ("기동성 높은", "min_ratings", {"기동성": 3}),
    ("단단한", "min_ratings", {"내구도": 3}), ("튼튼한", "min_ratings", {"내구도": 3}), ("맷집", "min_ratings", {"내구도": 3}),
    ("딜 센", "min_ratings", {"피해량": 3}), ("딜이 센", "min_ratings", {"피해량": 3}),
    ("정글러", "positions", "정글"), ("정글", "positions", "정글"), ("미드라이너", "positions", "미드"),
    ("미드", "positions", "미드"), ("바텀", "positions", "원딜"), ("원딜", "positions", "원딜"),
    ("서폿", "positions", "서폿"), ("탑솔러", "positions", "탑"), ("탑", "positions", "탑"),
    ("브루저", "roles", "전사"), ("전사", "roles", "전사"), ("탱커", "roles", "탱커"), ("마법사", "roles", "마법사"),
    ("메이지", "roles", "마법사"), ("암살자", "roles", "암살자"), ("어쌔신", "roles", "암살자"), ("서포터", "roles", "서포터"),
    ("스턴", "effects", "기절"), ("기절", "effects", "기절"), ("에어본", "effects", "에어본"), ("띄우는", "effects", "에어본"),
    ("속박", "effects", "속박"), ("둔화", "effects", "둔화"), ("슬로우", "effects", "둔화"), ("침묵", "effects", "침묵"),
    ("도발", "effects", "도발"), ("매혹", "effects", "매혹"), ("공포", "effects", "공포"), ("그랩", "effects", "끌어당기기"),
    ("끌어당기", "effects", "끌어당기기"), ("넉백", "effects", "밀쳐내기"), ("밀쳐", "effects", "밀쳐내기"),
    ("자힐", "effects", "회복"), ("흡혈", "effects", "회복"), ("회복", "effects", "회복"), ("힐", "effects", "회복"),
    ("실드", "effects", "보호막"), ("보호막", "effects", "보호막"),
    ("돌진기", "effects", "돌진"), ("돌진", "effects", "돌진"), ("이동기", "effects", "돌진"), ("대시", "effects", "돌진"),
    ("은신", "effects", "은신"), ("투명", "effects", "은신"), ("위장", "effects", "은신"),
    ("원거리", "range_type", "원거리"), ("근거리", "range_type", "근거리"), ("근접", "range_type", "근거리"),
    ("ad", "damage_type", "AD"), ("물리", "damage_type", "AD"), ("ap", "damage_type", "AP"),
    ("초보자", "max_difficulty", 3), ("초보", "max_difficulty", 3), ("입문", "max_difficulty", 3), ("쉬운", "max_difficulty", 3),
    ("쉬움", "max_difficulty", 3), ("어려운", "min_difficulty", 7), ("숙련자", "min_difficulty", 7), ("고수", "min_difficulty", 7),
]
# 데이터에 없는 조건 (반영하지 않고 화면에 알린다)
UNSUPPORTED_WORDS = ["여자", "여성", "남자", "남성", "성별", "요들", "인간", "출시", "신챔", "스킨", "가격", "승률", "픽률", "티어", "사기"]
# 조건이 아닌 말 (지우고 남은 말이 있으면 LLM이 챔피언 설명으로 판단한다)
FILLER = r"챔피언|챔프|추천|해\s*줘|찾아\s*줘|찾아|알려\s*줘|보여\s*줘|중에서|중에|중|있는|하는|할\s*만한|만한|이면서|그리고|이랑|하고|출신|계열|포지션|라인|역할|좀|거|것|뭐|누구|어떤|있어|하기|좋은|애들|들"


# 조건 탐색의 남은 말(분위기 · 설정)을 키워드로도 찾기 위한 주제어 묶음.
# 의미 검색만 쓰면 '얼음 관련 스킬'이 '스킬'에 끌려 애쉬 · 애니비아 · 세주아니를 후보로 못 가져온다(실측).
THEME_WORDS = {
    "얼음": ["얼음", "서리", "빙결", "냉기", "눈보라", "얼어", "빙하"],
    "불": ["화염", "불꽃", "불태", "불길", "불덩이", "용암"],
    "번개": ["번개", "전기", "벼락", "뇌전", "전류"],
    "그림자": ["그림자", "어둠", "암흑"],
    "독": ["독", "맹독", "독성"],
    "물": ["물", "바다", "파도", "해일"],
    "바람": ["바람", "회오리", "돌풍", "폭풍"],
    "빛": ["빛", "광선", "섬광", "태양"],
    "피": ["피", "혈", "흡혈"],
    "식물": ["식물", "덩굴", "나무", "꽃", "씨앗"],
    "동물": ["늑대", "여우", "고양이", "새", "곰", "개"],
}
_THEME_STOP = {"관련", "스킬", "쓰는", "사용", "사용하는", "기술", "능력", "가진", "느낌", "같은", "컨셉", "테마",
               "다루는", "다루", "쓰", "부리는", "부리"}
_THEME_ALL = {w for ws in THEME_WORDS.values() for w in ws} | set(THEME_WORDS)


def theme_terms(text: str) -> list[str]:
    """남은 말 → 본문에서 찾을 낱말. 주제어 묶음에 있으면 그 묶음 전체, 아니면 2글자 이상 낱말 그대로."""
    terms: list[str] = []
    for word in re.findall(r"[가-힣a-zA-Z]{1,}", text):
        stripped = re.sub(r"(을|를|이|가|은|는|의|으로|로|에|와|과)$", "", word)   # 조사 떼기 ('불을' → '불')
        if stripped and (stripped in _THEME_ALL or len(stripped) >= 2):
            word = stripped
        if word in _THEME_STOP or re.fullmatch(FILLER, word):
            continue
        group = next((ws for k, ws in THEME_WORDS.items() if word == k or word in ws), None)
        terms += group or ([word] if len(word) >= 2 else [])
    return list(dict.fromkeys(terms))


def parse_condition(text: str) -> tuple[dict, str, list[str]]:
    """자연어 조건 → (필터, 남은 말, 데이터에 없는 조건). 같은 문장이면 항상 같은 결과."""
    rest = " " + text.lower() + " "
    raw: dict = {}
    unsupported = [w for w in UNSUPPORTED_WORDS if w in rest]
    for w in unsupported:
        rest = rest.replace(w, " ")
    name = re.search(r"(?:이름이\s*)?['\"]?(\S{1,3}?)['\"]?\s*(?:\(으\)|으)?로\s*시작", rest)
    if name:
        raw["name_prefix"] = name.group(1)
        rest = rest.replace(name.group(0), " ")
    contains = re.search(r"이름에\s*['\"]?(\S{1,3}?)['\"]?\s*(?:이|가)?\s*(?:들어가는|들어간|들어|포함된|포함하는|포함)", rest)
    if contains:
        raw["name_contains"] = contains.group(1)
        rest = rest.replace(contains.group(0), " ")
    for value in REGIONS + RACES:
        if value in rest:
            raw.setdefault("races" if value in RACES else "region", [] if value in RACES else value)
            if value in RACES:
                raw["races"].append(value)
            rest = rest.replace(value, " ")
    for phrase, key, value in CONDITION_SYNONYMS:
        if phrase in rest:
            if key in ("roles", "positions", "effects"):
                raw.setdefault(key, [])
                if value not in raw[key]:
                    raw[key].append(value)
            elif key == "min_ratings":
                raw.setdefault(key, {}).update(value)
            else:
                raw.setdefault(key, value)
            rest = rest.replace(phrase, " ")
    if "아군 회복" in raw.get("effects", []) and "회복" in raw["effects"]:
        raw["effects"].remove("회복")
    rest = re.sub(FILLER, " ", rest)
    rest = re.sub(r"[^\w가-힣]+", " ", rest)
    leftover = " ".join(t for t in rest.split() if len(t) >= 2)
    return normalize_filters(raw), leftover, unsupported


def normalize_filters(raw: dict) -> dict:
    """LLM이 낸 필터에서 알 수 없는 값을 버린다."""
    f = {}
    pick = lambda key, allowed: [v for v in raw.get(key) or [] if v in allowed]
    for key, allowed in (("roles", ROLES), ("positions", POSITIONS), ("races", RACES), ("effects", EFFECTS)):
        values = pick(key, allowed)
        # 목록 전체를 고른 것은 조건이 아니다 (예: '요들'을 옮길 곳이 없어 역할 · 포지션을 다 채운 경우)
        if values and (key in ("races", "effects") or len(set(values)) < len(allowed)):
            f[key] = values
    if raw.get("region") in REGIONS:
        f["region"] = raw["region"]
    if raw.get("range_type") in ("원거리", "근거리"):
        f["range_type"] = raw["range_type"]
    if raw.get("damage_type") in ("AD", "AP"):
        f["damage_type"] = raw["damage_type"]
    ratings = {k: int(v) for k, v in (raw.get("min_ratings") or {}).items() if k in RATINGS and str(v).isdigit()}
    if ratings:
        f["min_ratings"] = ratings
    if isinstance(raw.get("max_difficulty"), int) and raw["max_difficulty"] < 10:
        f["max_difficulty"] = raw["max_difficulty"]
    if isinstance(raw.get("min_difficulty"), int) and raw["min_difficulty"] > 1:
        f["min_difficulty"] = raw["min_difficulty"]
    for key in ("name_prefix", "name_contains"):
        if isinstance(raw.get(key), str) and raw[key].strip():
            f[key] = raw[key].strip()
    return f


def matches(item: dict, f: dict) -> bool:
    """챔피언 하나가 필터를 모두 만족하는가. (LLM이 아니라 코드가 판정한다)"""
    if not set(f.get("roles", [])) <= set(item["roles"]):
        return False
    if f.get("positions") and not set(f["positions"]) & set(item.get("positions", [])):
        return False
    if f.get("races") and not set(f["races"]) & set(item.get("races", [])):
        return False
    if not set(f.get("effects", [])) <= set(item.get("effects", [])):
        return False
    for key in ("region", "range_type", "damage_type"):
        if key in f and item.get(key) != f[key]:
            return False
    for name, low in f.get("min_ratings", {}).items():
        if item.get("ratings", {}).get(name, 0) < low:
            return False
    if "max_difficulty" in f and not (1 <= item["difficulty"] <= f["max_difficulty"]):
        return False
    if "min_difficulty" in f and item["difficulty"] < f["min_difficulty"]:
        return False
    if "name_prefix" in f and not item["name"].startswith(f["name_prefix"]):
        return False
    if "name_contains" in f and f["name_contains"] not in item["name"]:
        return False
    return True


def describe_filter(f: dict) -> str:
    """적용한 필터를 사람이 읽는 문장으로 (화면 안내 · 선별 프롬프트)."""
    parts = []
    if f.get("roles"):
        parts.append(f"역할 {'·'.join(f['roles'])}")
    if f.get("positions"):
        parts.append(f"포지션 {'/'.join(f['positions'])}")
    if f.get("region"):
        parts.append(f"{f['region']} 출신")
    if f.get("races"):
        parts.append(f"종족 {'/'.join(f['races'])}")
    if f.get("range_type"):
        parts.append(f["range_type"])
    if f.get("damage_type"):
        parts.append(f["damage_type"])
    if f.get("effects"):
        parts.append(f"스킬 효과 {'·'.join(f['effects'])}")
    for name, low in f.get("min_ratings", {}).items():
        parts.append(f"{name} {low} 이상")
    if "max_difficulty" in f:
        parts.append(f"난이도 {f['max_difficulty']} 이하")
    if "min_difficulty" in f:
        parts.append(f"난이도 {f['min_difficulty']} 이상")
    if f.get("name_prefix"):
        parts.append(f"이름이 '{f['name_prefix']}'(으)로 시작")
    if f.get("name_contains"):
        parts.append(f"이름에 '{f['name_contains']}' 포함")
    return " · ".join(parts)


def item_metadata(item: dict) -> dict:
    """메타데이터 청크에 함께 저장할 필드. 조건 탐색 필터에 쓰는 값도 함께 넣는다."""
    return {
        "item_id": item["id"],
        "title": item_label(item),
        "url": item["url"],
        "source_kind": "meta",
        "difficulty": item["difficulty"],
        "region": item["region"],
        "range_type": item["range_type"],
    }


def item_card(item: dict) -> dict:
    """화면 카드에 쓰는 요약 (조건 탐색 결과 · 웹 화면)."""
    return {
        "id": item["id"],
        "label": item_label(item),
        "name": item["name"],
        "title": item["title"],
        "icon": item["icon"],
        "roles": item["roles"],
        "region": item["region"],
        "difficulty": item["difficulty"],
        "difficulty_text": difficulty_text(item["difficulty"]),
        "splash": champion_art(item, "splash"),
        "loading": champion_art(item, "loading"),
        "model": load_models().get(item["id"], []),
    }


@lru_cache(maxsize=1)
def load_models() -> dict[str, list[dict]]:
    """챔피언 3D 모델 부품 (scripts/build_models.py). 없으면 빈 dict — 화면은 스플래시만 보인다."""
    path = settings.data_dir / "models.json"
    return json.loads(path.read_text()) if path.exists() else {}


def champion_art(item: dict, kind: str) -> str:
    """기본 스킨 일러스트. splash = 가로 배경, loading = 세로 카드 (Data Dragon)."""
    return f"https://ddragon.leagueoflegends.com/cdn/img/champion/{kind}/{item['id']}_0.jpg"


def self_document_id(item: dict) -> str:
    """선택한 챔피언 자체를 다룬 외부 문서 = 유니버스 배경 이야기. 어떤 제외 규칙보다 우선해 항상 수집한다. (F2003 · F2004)"""
    return f"universe-champion-{item['universe_slug']}"


_PARTICLES = "은는이가을를의에과와도로만랑"


def find_refs(text: str, limit: int) -> list[dict]:
    """텍스트에 이름이 나온 아이템 · 룬. 긴 이름부터 찾고, 두 글자 이하 이름은 단어로 따로 쓰였을 때만 맞춘다
    ('경계해야'는 아이템 '경계'가 아니다)."""
    found, used = [], []
    for ref in sorted(load_refs(), key=lambda r: -len(r["name"])):
        name = ref["name"]
        if any(name in longer for longer in used):
            continue  # '무한의 대검'을 찾았으면 '대검'류 짧은 이름은 건너뛴다
        if len(name) <= 2:
            pattern = rf"(?<![가-힣]){re.escape(name)}(?=$|[^가-힣]|[{_PARTICLES}](?![가-힣]))"
            hit = re.search(pattern, text)
        else:
            hit = name in text
        if hit:
            found.append(ref)
            used.append(name)
        if len(found) >= limit:
            break
    return found
