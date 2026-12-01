"""프롬프트 세 개(+ 조건 탐색)의 역할과 출력 형식. (F2003 · F2004 · F2007 · F2011)

    프롬프트 1  검색어 추출   → JSON 객체 배열 [{"source", "query"}]  (어느 출처에서 무엇을 찾을지)
    프롬프트 2  후보 선별     → JSON 번호 배열   (본문을 받기 전에 버릴 문서를 정해 외부 호출을 줄인다)
    프롬프트 3  답변 생성     → 마크다운, 주장마다 [근거 N]
    조건 탐색   항목 선별     → JSON 객체 배열   (조건 해석은 규칙 — domain.parse_condition)
"""

from .domain import DOMAIN, ROLE

NOT_FOUND = "문서에서 확인되지 않습니다"

SOURCES_GUIDE = """- "patch"    : 공식 패치 노트. 능력치 · 스킬 · 아이템 수치 변경, 상향 · 하향을 물을 때. query에는 패치 버전(예: "26.20")이나 "최근 패치". 아이템 변경을 물으면 아이템 이름도 넣는다(예: "최근 패치 무한의 대검")
- "universe" : 공식 세계관(유니버스). 배경 이야기, 출신 지역, 다른 챔피언과의 관계를 물을 때. query에는 지역 이름이나 관련 챔피언 이름
- "wiki"     : 한국어 위키백과. 게임 일반 · 대회 · 애니메이션(아케인) 같은 게임 밖 배경을 물을 때. query에는 위키백과 검색어"""


def query_extraction(item_label: str, question: str, max_queries: int) -> str:
    return f"""너는 {ROLE}다. 사용자의 질문에 답하려면 어떤 외부 문서를 찾아야 하는지 정한다.

[{DOMAIN}] {item_label}
[질문] {question}

[찾을 수 있는 출처]
{SOURCES_GUIDE}

규칙
- 질문에 답하는 데 필요한 것만 최대 {max_queries}개 고른다. 스킬 설명처럼 챔피언 기본 정보로 답할 수 있으면 빈 배열도 된다.
- 이 {DOMAIN} 자신의 배경 이야기, 스킬, 공식 플레이 · 상대 팁, 아이템 · 룬 설명은 이미 따로 있으므로 찾지 않는다.
- 다른 설명 없이 JSON 배열만 출력한다.
  예: [{{"source": "patch", "query": "최근 패치"}}, {{"source": "universe", "query": "아이오니아"}}]"""


def candidate_selection(item_label: str, question: str, candidates: list[dict]) -> str:
    listing = "\n".join(
        f"{n}. [{c['source_label']}] {c['title']} — {c['snippet'][:150]}"
        for n, c in enumerate(candidates, start=1)
    )
    return f"""너는 {ROLE}다. 아래 후보 문서 중 질문에 답하는 근거로 쓸 문서만 고른다.

[{DOMAIN}] {item_label}
[질문] {question}

[후보 문서 — 출처 · 제목 · 요약]
{listing}

규칙
- 이 {DOMAIN} 또는 질문 내용과 직접 관련된 문서만 고른다. 이름만 겹치는 동음이의 문서, 목록 문서는 버린다.
- 패치 노트는 질문이 '최근'을 물으면 최신 버전 위주로, 특정 버전을 물으면 그 버전만 고른다.
- 최대 5개까지 고른다. 쓸 문서가 없으면 빈 배열을 출력한다.
- 다른 설명 없이 고른 번호의 JSON 배열만 출력한다. 예: [1, 3]"""


def answer_generation(context: str, item_label: str, question: str, task_instruction: str = "",
                      note: str = "") -> str:
    task = f"\n[작업]\n{task_instruction}\n" if task_instruction else ""
    note = f"- {note}\n" if note else ""
    return f"""너는 {ROLE}다. 아래 [문서]에 있는 내용만 사용해 한국어로 답한다.

규칙
- [문서]에 없는 내용은 추측하거나 일반 지식(학습한 게임 지식 포함)으로 채우지 않는다. 게임은 패치로 자주 바뀌므로 특히 수치는 문서에 있는 것만 쓴다.
- 답할 내용이 [문서]에 없으면 "{NOT_FOUND}"라고 분명히 말한다.
- 문서에서 온 주장마다 문장 끝에 [근거 N] 형태로 번호를 붙인다. 여러 개면 한 괄호 안에 번호만 쓴다: [근거 1, 3].
- 문서에 없는 번호는 쓰지 않는다.
- 이전 대화는 질문의 맥락을 이해하는 데만 쓴다. 이전 답변 내용도 [문서]로 다시 확인되어야 쓴다.
- 강조(**굵게**)는 쓰지 않는다. 핵심 수치는 '이전 ⇒ 이후' 형식이나 목록으로 드러낸다.
{note}{task}
[문서]
{context}

[{DOMAIN}]
{item_label}

[질문]
{question}"""


def standalone_question(item_label: str, turns: str, question: str) -> str:
    return f"""이전 대화를 보고, 마지막 질문을 이전 대화 없이도 뜻이 통하는 한 문장 질문으로 바꾼다.

[{DOMAIN}] {item_label}
[이전 대화]
{turns}

[마지막 질문] {question}

규칙
- '그거', '그 전 패치', '아까 그 스킬'처럼 가리키는 말은 이전 대화에서 찾은 구체적인 이름 · 패치 버전으로 바꾼다.
  예: 이전 답변이 26.21 패치를 말했고 질문이 '그럼 그 전 패치는?'이면 → '{item_label}는 26.21보다 이전 패치에서 어떻게 바뀌었어?'
- 이미 혼자서 뜻이 통하는 질문이면 그대로 쓴다. 새로운 내용을 덧붙이거나 답하지 않는다.
- 다른 설명 없이 바꾼 질문 한 문장만 출력한다."""


def explore_selection(condition: str, candidates: list[dict], applied: str = "") -> str:
    listing = "\n\n".join(f"<{c['id']}>\n{c['text'][:1000]}" for c in candidates)
    applied = (f"\n[이미 확인된 조건] 후보는 모두 {applied} 조건을 만족하도록 걸러져 있다. "
               "이 조건으로는 후보를 빼지 말고, 나머지 조건만 확인한다. "
               "나머지 조건이 없으면(조건이 모두 이미 확인됐으면) 후보를 모두 고른다.\n") if applied else ""
    return f"""너는 {ROLE}다. 사용자의 조건에 맞는 {DOMAIN}만 아래 후보에서 고른다.

[조건] {condition}
{applied}
[후보 — <ID> 다음에 정보]
{listing}

규칙
- 조건을 하나씩 모두 확인한다. 하나라도 후보 정보로 확인되지 않거나 어긋나면 고르지 않는다.
- 난이도는 1~3 쉬움, 4~6 보통, 7~10 어려움으로 본다.
- 최대 10개. 맞는 것이 없으면 빈 배열.
- 다른 설명 없이 JSON 배열만 출력한다.
  예: [{{"id": "Ahri", "reason": "조건에 맞는 이유 한 문장"}}]"""


