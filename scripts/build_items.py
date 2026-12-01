"""챔피언 메타데이터 · 패치 목록 만들기 (F2001 데이터 준비). 새 패치가 나오면 다시 실행한다.

    python scripts/build_items.py

출처
    - Riot Data Dragon (ko_KR)  : 챔피언(이름 · 칭호 · 역할 · 난이도 · 능력치 · 스킬 · 짧은 배경 · 공식 플레이 / 상대 팁)
                                  아이템(소환사의 협곡 구매 가능) · 룬
    - LoL 유니버스 검색 인덱스   : 출신 지역 · 종족(다르킨 · 요들 · 바스타야 등)
    - Meraki Analytics (MIT)     : 주 포지션(탑 · 정글 · 미드 · 원딜 · 서폿), 피해 유형(AD / AP), 군중 제어 · 기동성 · 내구도 평가(1~3)
    - LoL 패치 노트 목록         : 패치마다 바뀐 챔피언 · 아이템 (data/patches.json, 수집 단계의 검색 인덱스로 쓴다)

결과: data/champions.json · data/items.json · data/runes.json · data/patches.json
"""

import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ragapp import http  # noqa: E402
from ragapp.config import settings  # noqa: E402
from ragapp.sources import patchnotes, universe  # noqa: E402
from ragapp.sources.text import html_to_text  # noqa: E402

DDRAGON = "https://ddragon.leagueoflegends.com"
ROLES = {"Fighter": "전사", "Tank": "탱커", "Mage": "마법사", "Assassin": "암살자",
         "Marksman": "원거리 딜러", "Support": "서포터"}
SKILL_KEYS = ["Q", "W", "E", "R"]
MERAKI = "https://cdn.merakianalytics.com/riot/lol/resources/latest/en-US/champions.json"
POSITIONS = {"TOP": "탑", "JUNGLE": "정글", "MIDDLE": "미드", "BOTTOM": "원딜", "SUPPORT": "서폿"}
DAMAGE = {"PHYSICAL_DAMAGE": "AD", "MAGIC_DAMAGE": "AP"}
# 스킬 설명(패시브 포함)에 이 말이 나오면 그 효과가 있다고 본다 (조건 탐색 필터)
EFFECT_KEYWORDS = {
    "기절": r"기절", "에어본": r"에어본|공중으로 띄|띄워", "속박": r"속박", "둔화": r"둔화", "침묵": r"침묵",
    "도발": r"도발", "매혹": r"매혹", "공포": r"공포", "끌어당기기": r"끌어당|끌고", "밀쳐내기": r"밀쳐|밀어",
    "보호막": r"보호막", "회복": r"회복", "돌진": r"돌진|도약|순간이동|뛰어|질주", "은신": r"은신|투명|위장",
}


def skill_effects(champ: dict) -> list[str]:
    text = " ".join(html_to_text(s["description"] + " " + s.get("tooltip", "")) for s in champ["spells"])
    text += " " + html_to_text(champ["passive"]["description"])
    effects = [name for name, pattern in EFFECT_KEYWORDS.items() if name != "회복" and re.search(pattern, text)]
    # 회복 · 보호막은 '아군에게 주는지'가 중요하다(힐러 · 실드 서포터). 문장 단위로 본다. 마나 회복은 회복이 아니다.
    sentences = re.split(r"(?<=[.!?다])\s+|\n", text)
    heals = [x for x in sentences if "회복" in x and "마나" not in x and "기력" not in x]
    if heals:
        effects.append("회복")
    if any("아군" in x for x in heals):
        effects.append("아군 회복")
    if any("보호막" in x and "아군" in x for x in sentences):
        effects.append("아군 보호막")
    return effects


def universe_races(slug: str) -> list[str]:
    """유니버스 챔피언 문서의 종족. 없으면 빈 목록."""
    if not slug:
        return []
    data = http.get_json(f"{universe.API}/champions/{slug}/index.json")
    return [r["name"] for r in data["champion"].get("races", [])]


def build_champions() -> dict:
    version = http.get_json(f"{DDRAGON}/api/versions.json")[0]
    data = http.get_json(f"{DDRAGON}/cdn/{version}/data/ko_KR/championFull.json")["data"]
    lore_index = universe.index()["champions"]
    meraki = http.get_json(MERAKI)
    meraki_by_key = {str(m["id"]): m for m in meraki.values()}

    champions = []
    for champ in data.values():
        slug = champ["id"].lower()
        # 유니버스 slug가 다른 챔피언(예: 레나타 글라스크)은 한국어 이름으로 찾는다.
        lore_slug = slug if slug in lore_index else next(
            (s for s, c in lore_index.items() if c["name"] == champ["name"]), "")
        lore = lore_index.get(lore_slug, {})
        stats = champ["stats"]
        extra = meraki_by_key.get(champ["key"], {})
        ratings = extra.get("attributeRatings", {})
        champions.append({
            "id": champ["id"],
            "key": int(champ["key"]),   # 챔피언 번호 — 공식 스킬 영상 · 선택 대사 파일 이름에 쓴다
            "slug": slug,
            "name": champ["name"],
            "title": champ["title"],
            "roles": [ROLES.get(t, t) for t in champ["tags"]],
            "region": universe.faction_name(lore.get("associated-faction-slug", "")) or "무소속",
            "difficulty": champ["info"]["difficulty"],
            "range_type": "원거리" if stats["attackrange"] >= 300 else "근거리",
            "attack_range": stats["attackrange"],
            "resource": champ.get("partype", ""),
            "stats": {k: stats[k] for k in ("hp", "armor", "spellblock", "attackdamage", "movespeed")},
            "passive": {"name": champ["passive"]["name"], "text": html_to_text(champ["passive"]["description"])},
            "skills": [
                {"key": key, "name": s["name"], "text": html_to_text(s["description"])}
                for key, s in zip(SKILL_KEYS, champ["spells"])
            ],
            "blurb": html_to_text(champ["lore"]),
            "positions": [POSITIONS[p] for p in extra.get("positions", []) if p in POSITIONS],
            "damage_type": DAMAGE.get(extra.get("adaptiveType", ""), ""),
            "ratings": {"군중 제어": ratings.get("control", 0), "기동성": ratings.get("mobility", 0),
                        "내구도": ratings.get("toughness", 0), "피해량": ratings.get("damage", 0),
                        "보조 능력": ratings.get("utility", 0)},
            "races": universe_races(lore_slug),
            "effects": skill_effects(champ),
            "ally_tips": champ.get("allytips", []),
            "enemy_tips": champ.get("enemytips", []),
            "icon": f"{DDRAGON}/cdn/{version}/img/champion/{champ['image']['full']}",
            "universe_slug": lore_slug,
            "url": f"https://www.leagueoflegends.com/ko-kr/champions/{slug}/",
        })
    champions.sort(key=lambda c: c["name"])
    return {"version": version, "champions": champions}


def build_items(version: str) -> list[dict]:
    """소환사의 협곡에서 살 수 있는 아이템. 이름이 같은 변형(아레나 · 오른 강화 등)은 하나만 남긴다."""
    data = http.get_json(f"{DDRAGON}/cdn/{version}/data/ko_KR/item.json")["data"]
    items = {}
    for item_id, item in sorted(data.items(), key=lambda kv: int(kv[0])):
        if not (item.get("maps", {}).get("11") and item.get("gold", {}).get("purchasable")
                and item.get("inStore", True) and not item.get("requiredChampion")):
            continue
        if item["name"] in items:
            continue
        items[item["name"]] = {
            "id": item_id,
            "name": item["name"],
            "gold": item["gold"]["total"],
            "summary": item.get("plaintext", ""),
            "text": html_to_text(item["description"].replace("<attention>", "").replace("</attention>", "")),
            "builds_from": [data[i]["name"] for i in item.get("from", []) if i in data],
            "builds_into": sorted({data[i]["name"] for i in item.get("into", []) if i in data}),
            "icon": f"{DDRAGON}/cdn/{version}/img/item/{item['image']['full']}",
        }
    return sorted(items.values(), key=lambda i: i["name"])


def build_runes(version: str) -> list[dict]:
    trees = http.get_json(f"{DDRAGON}/cdn/{version}/data/ko_KR/runesReforged.json")
    runes = []
    for tree in trees:
        for slot_no, slot in enumerate(tree["slots"]):
            for rune in slot["runes"]:
                runes.append({
                    "id": str(rune["id"]),
                    "name": rune["name"],
                    "tree": tree["name"],
                    "slot": "핵심 룬" if slot_no == 0 else f"{slot_no}번째 줄",
                    "text": html_to_text(rune["longDesc"]),
                    "icon": f"{DDRAGON}/cdn/img/{rune['icon']}",
                })
    return runes


def build_patches(champion_names: set[str]) -> list[dict]:
    patches = []
    for patch in patchnotes.list_patches():
        changed = patchnotes.changed(patch["url"])
        champions = {s: n for s, n in changed.items() if n in champion_names}
        items = {s: n for s, n in changed.items() if n not in champion_names}
        patches.append({**patch, "champions": champions, "items": items})
        print(f"  {patch['version']} 패치 — 챔피언 {len(champions)}명 · 그 밖의 변경(아이템 등) {len(items)}건")
    return patches


def main() -> None:
    out = settings.data_dir
    print("챔피언 데이터 받는 중 (Data Dragon · 유니버스)")
    champ_data = build_champions()
    champions = champ_data["champions"]
    missing = Counter()
    for c in champions:
        for field in ("region", "universe_slug", "blurb", "positions", "damage_type"):
            if not c[field]:
                missing[field] += 1
    (out / "champions.json").write_text(json.dumps(
        {"built_at": date.today().isoformat(), "ddragon_version": champ_data["version"],
         "count": len(champions), "champions": champions},
        ensure_ascii=False, indent=1,
    ))
    print(f"저장: data/champions.json — {len(champions)}명 (Data Dragon {champ_data['version']})")
    print(f"  빠진 값: {dict(missing) or '없음'}")

    print(f"  공식 플레이 · 상대 팁이 없는 챔피언: {sum(1 for c in champions if not c['ally_tips'])}명 (최근 챔피언)")
    print(f"  종족: {dict(Counter(r for c in champions for r in c['races']))}")
    print(f"  포지션: {dict(Counter(p for c in champions for p in c['positions']))}")
    print(f"  스킬 효과: {dict(Counter(e for c in champions for e in c['effects']))}")

    items = build_items(champ_data["version"])
    (out / "items.json").write_text(json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=1))
    runes = build_runes(champ_data["version"])
    (out / "runes.json").write_text(json.dumps({"count": len(runes), "runes": runes}, ensure_ascii=False, indent=1))
    print(f"저장: data/items.json — 아이템 {len(items)}개 · data/runes.json — 룬 {len(runes)}개")

    print("패치 노트 목록 받는 중")
    patches = build_patches({c["name"] for c in champions})
    (out / "patches.json").write_text(json.dumps(
        {"built_at": date.today().isoformat(), "patches": patches}, ensure_ascii=False, indent=1,
    ))
    print(f"저장: data/patches.json — 패치 {len(patches)}개")


if __name__ == "__main__":
    main()
