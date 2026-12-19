"""Turn a namu.wiki enemy survey (a JSON array of {kr, en, role, where, parts, note, source}, collected by hand from
the Korean wiki) into limbex/curated/enemy_roles.json: unit id -> role, where it appears, notes, sources. Units are
matched by their in-game Korean name (localization Enemies / Assist).

    python tools/curate_enemy_roles.py <survey.json> <game folder>

The survey itself isn't kept in the repository; the curated table is, with its sources.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROLES = {"최종보스": "final_boss", "중간보스": "mid_boss", "보스": "boss", "일반": "regular", "지원": "support", "기믹": "mechanism"}
RANK = ["final_boss", "mid_boss", "boss", "regular", "support", "mechanism", None]  # a unit named twice keeps the first
# settled by hand: names namu writes differently from the game (checked against the game's Korean names, 2026-12-19)
OVERRIDES = {"마음을 찢는 / 꿰뚫는 / 부수는 검": [1225, 1226, 1227],  # the three swords: one namu heading
             "나생접": [9563, 9567],  # Railway line 6: in game "굴절된 나생접::고치" / "::나비"
             "호엔하임": [400008]}  # the support unit "로보토미 E.G.O::램프 호엔하임"


def norm(s):
    return re.sub(r"[\s·\-:,.()\[\]「」『』~!'\"’]+", "", s or "").lower()


def game_names(game):
    """{Korean name: {unit ids}} from the install's localization."""
    loc = Path(game) / "LimbusCompany_Data" / "Assets" / "Resources_moved" / "Localize" / "kr"
    out = {}
    for table in ("Enemies", "Assist"):
        for f in sorted(loc.glob(f"KR_{table}*.json")):
            for e in json.loads(f.read_text(encoding="utf-8-sig")).get("dataList", []):
                if e.get("name"):
                    out.setdefault(e["name"].strip(), set()).add(e["id"])
    return out


def match(kr, names):
    if kr in OVERRIDES:
        return set(OVERRIDES[kr])
    if kr in names:
        return set(names[kr])
    by_norm = {}
    for n, ids in names.items():
        by_norm.setdefault(norm(n), set()).update(ids)
    if norm(kr) in by_norm:
        return set(by_norm[norm(kr)])
    ids = set()  # "A/B" headings and "(office)" disambiguators
    for part in re.split(r"\s*/\s*", kr):
        part = re.sub(r"\s*\([^)]*\)\s*$", "", part).strip()
        ids |= names.get(part) or by_norm.get(norm(part)) or set()
    if ids:
        return ids
    hits = [n for n in names if len(norm(kr)) >= 2 and norm(kr) in norm(n)]  # a titled in-game name, if unique
    return set(names[hits[0]]) if len(hits) == 1 else set()


def curate(rows, names):
    """-> ({unit id: entry}, [rows that matched nothing])"""
    units, unmatched = {}, []
    for r in rows:
        ids = match((r.get("kr") or "").strip(), names)
        if not ids:
            unmatched.append(r)
            continue
        role = ROLES.get(r.get("role"))
        for i in sorted(ids):
            u = units.setdefault(str(i), {"kr": r.get("kr"), "role": None, "where": [], "notes": [], "sources": []})
            if RANK.index(role) < RANK.index(u["role"]):
                u["role"] = role
            u["where"] += [w for w in r.get("where") or [] if w not in u["where"]]
            if r.get("note") and r["note"] not in u["notes"]:
                u["notes"].append(r["note"])
            if r.get("source") and r["source"] not in u["sources"]:
                u["sources"].append(r["source"])
    return units, unmatched


def main(survey, game):
    rows = json.loads(Path(survey).read_text(encoding="utf-8-sig"))
    units, unmatched = curate(rows, game_names(game))
    out = {"about": "Enemy roles (최종보스 final boss, 중간보스 mid-boss, 보스 boss, 일반 regular, 지원 support, 기믹 mechanism) as "
                    "namu.wiki states them, collected 2026-12-19 and matched to units by in-game Korean name. The game's own data "
                    "has no mid-boss tier. 'role' null: namu states no tier.", **units}
    dst = ROOT / "limbex" / "curated" / "enemy_roles.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(units)} units from {len(rows) - len(unmatched)} of {len(rows)} entries -> {dst}")
    for r in unmatched:
        print(f"  unmatched: {r.get('kr')} ({r.get('role')})")


if __name__ == "__main__":
    main(*sys.argv[1:3])
