"""한국어 위키백과 — 게임 · 대회 · 세계관 같은 배경 문서. (보조 출처, CC BY-SA 4.0)"""

import html
import re

from .. import http

API_URL = "https://ko.wikipedia.org/w/api.php"


def _query(params: dict) -> dict:
    return http.get_json(API_URL, {**params, "format": "json", "formatversion": 2})


def search(query: str, limit: int = 5) -> list[dict]:
    """검색어로 후보 문서를 찾는다. 본문 없이 제목 · 요약만 돌려준다."""
    data = _query({"action": "query", "list": "search", "srsearch": query, "srlimit": limit})
    return [
        {
            "doc_id": f"wiki-{item['pageid']}",
            "title": item["title"],
            "snippet": html.unescape(re.sub(r"<[^>]+>", "", item.get("snippet", ""))),
        }
        for item in data["query"]["search"]
    ]


def fetch(title: str) -> dict | None:
    """문서 제목으로 본문과 원문 URL을 받는다. 없는 문서면 None."""
    data = _query({
        "action": "query", "prop": "extracts|info", "titles": title,
        "explaintext": 1, "inprop": "url", "redirects": 1,
    })
    page = data["query"]["pages"][0]
    if page.get("missing") or "pageid" not in page:
        return None
    return {
        "doc_id": f"wiki-{page['pageid']}",
        "title": page["title"],
        "url": page["fullurl"],
        "text": page.get("extract", ""),
    }
