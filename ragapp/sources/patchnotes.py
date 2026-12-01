"""LoL 패치 노트 (한국어) — 챔피언별 변경 사항.

패치 노트 한 편에서 바뀐 챔피언 · 아이템은 각각 `h3.change-title#patch-<slug>`로 시작한다.
(챔피언은 한 블록에 하나씩, 아이템은 한 블록에 여러 개가 이어진다.) h3 경계로 구역을 나눠
한 챔피언 · 아이템의 변경만 떼어 근거 문서로 쓴다.

    list_patches()    패치 노트 목록 (최신순)
    changed(url)      그 패치에서 바뀐 챔피언 · 아이템 {slug: 한국어 이름}   ← data/patches.json 만들 때
    search()          이 챔피언(또는 검색어에 나온 아이템)이 바뀐 패치를 후보로 준다
    fetch()           그 패치에서 해당 구역만 본문으로 준다
"""

import json
import re
from functools import lru_cache

from .. import http
from ..config import settings
from .text import html_to_text

SITE = "https://www.leagueoflegends.com"
LIST_URL = f"{SITE}/ko-kr/news/tags/patch-notes/"
_LINK = re.compile(r"/ko-kr/news/game-updates/(league-of-legends-patch-(\d+)-(\d+)-notes)")
_TITLE = re.compile(r'<h3 class="change-title" id="patch-([A-Za-z0-9\'-]+)">(.*?)</h3>', re.S)
_H2 = re.compile(r"<h2[^>]*>(.*?)</h2>", re.S)


def list_patches() -> list[dict]:
    markup = http.get(LIST_URL).text
    patches, seen = [], set()
    for slug, major, minor in _LINK.findall(markup):
        if slug not in seen:
            seen.add(slug)
            patches.append({"version": f"{major}.{minor}", "url": f"{SITE}/ko-kr/news/game-updates/{slug}/"})
    return patches


def _blocks(markup: str) -> list[dict]:
    """구역 목록. h3 하나에서 다음 h3 또는 h2(섹션 제목)까지가 한 구역이다.
    같은 챔피언이 여러 섹션(일반 · 무작위 총력전 등)에 나올 수 있다."""
    start = markup.find('id="patch-notes-container"')
    markup = markup[start:] if start >= 0 else markup
    headings = [(m.start(), html_to_text(m.group(1))) for m in _H2.finditer(markup)]
    titles = list(_TITLE.finditer(markup))
    blocks = []
    for n, title in enumerate(titles):
        end = titles[n + 1].start() if n + 1 < len(titles) else len(markup)
        next_h2 = next((pos for pos, _ in headings if title.end() < pos < end), end)
        blocks.append({
            "slug": title.group(1).lower(),
            "name": html_to_text(title.group(2)),
            "section": next((h for pos, h in reversed(headings) if pos < title.start()), ""),
            "text": html_to_text(markup[title.end():next_h2]),
        })
    return blocks


@lru_cache(maxsize=32)
def _page(url: str) -> str:
    return http.get(url).text


def _keyed(blocks: list[dict]) -> dict[str, tuple[str, str]]:
    """구역 → {키: (slug, 이름)}. 구역은 (slug, 이름)으로 구분한다.
    Riot 페이지가 신규 챔피언 구역에 다른 챔피언의 id를 잘못 붙이기도 한다
    (26.21 로크 → patch-leesin, 26.20 유나라 → patch-vayne). slug만으로 묶으면 두 챔피언이 섞이므로,
    같은 slug에 이름이 둘 이상이면 두 번째부터 '<slug>--<n>' 키를 쓴다."""
    names: dict[str, list[str]] = {}
    for b in blocks:
        names.setdefault(b["slug"], [])
        if b["name"] not in names[b["slug"]]:
            names[b["slug"]].append(b["name"])
    return {(slug if n == 0 else f"{slug}--{n}"): (slug, name)
            for slug, ns in names.items() for n, name in enumerate(ns)}


def changed(url: str) -> dict[str, str]:
    return {key: name for key, (_, name) in _keyed(_blocks(_page(url))).items()}


# ── 수집기가 쓰는 부분 ──────────────────────────────────────────────

@lru_cache(maxsize=1)
def patch_index() -> list[dict]:
    """scripts/build_items.py 가 만든 data/patches.json — [{version, url, champions: {slug: name}}]"""
    path = settings.data_dir / "patches.json"
    return json.loads(path.read_text())["patches"] if path.exists() else []


def doc_id(version: str, slug: str) -> str:
    return f"patch-{version.replace('.', '-')}-{slug}"


def _find(patch: dict, slug: str, name: str) -> str | None:
    """이 챔피언의 구역 키. 한국어 이름을 먼저 맞춘다 — Riot 페이지의 id가 틀린 경우가 있다(_keyed 참고).
    이름이 없을 때만 slug로 맞춘다(패치 노트 slug는 Data Dragon과 다를 수 있다: wukong ↔ monkeyking)."""
    champions = patch["champions"]
    for key, patch_name in champions.items():
        if patch_name == name:
            return key
    for key in champions:
        if key == slug or key.replace("-", "") == slug:
            return key
    return None


def search(slug: str, name: str, query: str = "", limit: int = 5) -> list[dict]:
    """이 챔피언이 바뀐 패치를 최신순으로 준다. 검색어에 '26.18' 같은 버전이 있으면 그 패치만.
    검색어에 아이템 이름이 있으면 그 아이템이 바뀐 패치도 함께 준다."""
    versions = set(re.findall(r"\d+\.\d+", query))
    # '26.21보다 이전 패치' · '26.21 전에는'처럼 물으면 그 버전보다 오래된 패치를 준다
    before = bool(versions) and bool(re.search(r"이전|전에|전 패치|보다 전|before|older", query))
    order = lambda v: tuple(int(x) for x in v.split("."))
    oldest_asked = min((order(v) for v in versions), default=None)
    results = []
    for patch in patch_index():
        if before and order(patch["version"]) >= oldest_asked:
            continue
        if versions and not before and patch["version"] not in versions:
            continue
        patch_slug = _find(patch, slug, name)
        if patch_slug:
            results.append({
                "doc_id": doc_id(patch["version"], patch_slug),
                "title": f"{patch['version']} 패치 노트 — {name}",
                "snippet": f"{patch['version']} 패치에서 {name}의 능력치 · 스킬이 변경됨",
            })
        for item_slug, item_name in patch.get("items", {}).items():
            if item_name in query:
                results.append({
                    "doc_id": doc_id(patch["version"], item_slug),
                    "title": f"{patch['version']} 패치 노트 — {item_name} (아이템)",
                    "snippet": f"{patch['version']} 패치에서 아이템 {item_name}이(가) 변경됨",
                })
    return results[:limit]


def fetch(doc: str) -> dict | None:
    match = re.fullmatch(r"patch-(\d+)-(\d+)-([a-z0-9'-]+)", doc)
    if not match:
        return None
    version, key = f"{match.group(1)}.{match.group(2)}", match.group(3)
    patch = next((p for p in patch_index() if p["version"] == version), None)
    if not patch:
        return None
    blocks = _blocks(_page(patch["url"]))
    slug, name = _keyed(blocks).get(key, (key, None))
    blocks = [b for b in blocks if b["slug"] == slug and (name is None or b["name"] == name)]
    if not blocks:
        return None
    parts = [f"[{b['section']}]\n{b['text']}" if b["section"] else b["text"] for b in blocks]
    return {
        "doc_id": doc,
        "title": f"{version} 패치 노트 — {blocks[0]['name']}",
        "url": f"{patch['url']}#patch-{slug}",
        "text": f"{version} 패치 노트 · {blocks[0]['name']} 변경 사항\n\n" + "\n\n".join(parts),
    }
