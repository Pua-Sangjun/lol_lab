"""LoL 유니버스 (Riot 공식 세계관 사이트) — 챔피언 배경 이야기 · 지역 문서. (한국어)

    search()  유니버스 검색 인덱스(챔피언 · 지역)에서 이름이 맞는 문서를 찾는다
    fetch()   배경 이야기 또는 지역 개요 본문
"""

from functools import lru_cache

from .. import http
from .text import html_to_text

API = "https://universe-meeps.leagueoflegends.com/v1/ko_kr"
PAGE = "https://universe.leagueoflegends.com/ko_KR"


@lru_cache(maxsize=1)
def index() -> dict:
    """{"champions": {slug: {...}}, "factions": {slug: {...}}}"""
    data = http.get_json(f"{API}/search/index.json")
    return {
        "champions": {c["slug"]: c for c in data["champions"]},
        "factions": {f["slug"]: f for f in data["factions"]},
    }


def faction_name(slug: str) -> str:
    faction = index()["factions"].get(slug)
    return faction["name"] if faction else ""


def champion_doc_id(slug: str) -> str:
    return f"universe-champion-{slug}"


def _matches(name: str, query: str) -> bool:
    """이름이 검색어에 들어 있거나 검색어가 이름에 들어 있으면 맞다. 한 글자 이름(예: 렐)은 정확히 같을 때만."""
    if not name or not query:
        return False
    if len(name) < 2 or len(query) < 2:
        return name == query
    return name in query or query in name


def search(query: str, limit: int = 5) -> list[dict]:
    """이름 · 칭호 · 지역 이름이 검색어와 겹치는 챔피언 · 지역 문서를 후보로 준다."""
    query = query.strip()
    results = []
    for slug, faction in index()["factions"].items():
        if _matches(faction["name"], query):
            results.append({
                "doc_id": f"universe-faction-{slug}",
                "title": f"{faction['name']} (지역)",
                "snippet": html_to_text(faction.get("description", ""))[:150],
            })
    for slug, champion in index()["champions"].items():
        names = (champion["name"], champion.get("title", ""))
        if any(_matches(n, query) for n in names):
            results.append({
                "doc_id": champion_doc_id(slug),
                "title": f"{champion['name']} 배경 이야기",
                "snippet": f"{faction_name(champion.get('associated-faction-slug', ''))} 출신 챔피언의 공식 배경 이야기",
            })
    return results[:limit]


def fetch(doc_id: str) -> dict | None:
    kind, _, slug = doc_id.removeprefix("universe-").partition("-")
    if kind == "champion":
        data = http.get_json(f"{API}/champions/{slug}/index.json")
        champion = data["champion"]
        related = ", ".join(r["name"] for r in data.get("related-champions", []))
        header = [
            f"{champion['name']} — {champion.get('title', '')}",
            f"지역: {faction_name(champion.get('associated-faction-slug', ''))}",
            f"스토리상 관련 챔피언: {related}" if related else "",
        ]
        body = html_to_text(champion["biography"]["full"])
        return {
            "doc_id": doc_id,
            "title": f"{champion['name']} 배경 이야기",
            "url": f"{PAGE}/champion/{slug}/",
            "text": "\n".join(h for h in header if h) + "\n\n" + body,
        }
    if kind == "faction":
        data = http.get_json(f"{API}/factions/{slug}/index.json")
        faction = data["faction"]
        members = ", ".join(c["name"] for c in data.get("associated-champions", []))
        return {
            "doc_id": doc_id,
            "title": f"{faction['name']} (지역)",
            "url": f"{PAGE}/region/{slug}/",
            "text": html_to_text(faction["overview"]["short"]) + (f"\n\n이 지역 출신 챔피언: {members}" if members else ""),
        }
    return None
