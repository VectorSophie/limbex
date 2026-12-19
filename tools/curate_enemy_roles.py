"""Turn a namu.wiki enemy survey (a JSON array of {kr, en, role, where, parts, note, source}, collected by hand from
the Korean wiki) into limbex/curated/enemy_roles.json: unit id -> role, where it appears, notes, sources. Units are
matched by their in-game Korean name (localization Enemies / Assist).

    python tools/curate_enemy_roles.py <survey.json> <game folder> <catalog.sqlite>

The survey itself isn't kept in the repository; the curated table is, with its sources.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROLES = {"최종보스": "final_boss", "중간보스": "mid_boss", "보스": "boss", "일반": "regular", "지원": "support", "기믹": "mechanism"}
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


# namu's mode headings -> limbex encounter modes; the story family is lenient because namu files Intervallos and events
# under 스토리 while the game keeps them in a separate chapter
STORY = {"story", "event", "walpurgis"}
MODES = {"스토리": STORY, "이벤트": STORY, "발푸르기스의 밤": STORY, "거울 던전": {"mirror_dungeon"}, "거울굴절철도": {"railway"},
         "채광": {"luxcavation"}, "도상구축": {"schemacraft"}, "사영전투": {"reflectrial"}}
# designations namu uses beside the tier, found in a claim's note or place
DESIGNATIONS = {"히든 보스": "hidden_boss", "층 보스": "floor_boss", "이벤트 보스": "event_boss", "필수 보스": "required_boss",
                "선택 보스": "optional_boss", "소환": "summon", "기믹": "mechanism", "페이즈": "phase"}


def curate(rows, names, unit_modes):
    """-> ({unit id: [claim]}, {"unmatched": [rows], "ambiguous": [{kr, candidates, kept, source}]}).
    Every row stays its own claim (role, designations, where, note, source). A name that hits several units keeps only
    those whose game encounters fit the claim's modes; a unique name is trusted; anything else is reported."""
    units, report = {}, {"unmatched": [], "ambiguous": []}
    for r in rows:
        kr = (r.get("kr") or "").strip()
        ids = sorted(match(kr, names))
        if not ids:
            report["unmatched"].append(r)
            continue
        want = set().union(*(MODES.get(w.get("mode"), set()) for w in r.get("where") or [])) if r.get("where") else set()
        fit = [i for i in ids if not want or unit_modes.get(i, set()) & want]
        kept = fit if len(ids) > 1 else ids
        if fit != ids:
            report["ambiguous"].append({"kr": kr, "candidates": ids, "kept": kept, "source": r.get("source")})
        text = " ".join([r.get("note") or ""] + [w.get("detail") or "" for w in r.get("where") or []])
        claim = {"kr": kr, "role": ROLES.get(r.get("role")), "designations": [v for k, v in DESIGNATIONS.items() if k in text],
                 "where": r.get("where") or [], "note": r.get("note"), "source": r.get("source")}
        for i in kept:
            units.setdefault(i, []).append(claim)
    return units, report


def unit_modes(catalog_path, game):
    """{unit id: {modes}} from the game's own stage data (limbex.encounters)."""
    sys.path.insert(0, str(ROOT))
    from limbex import catalog, encounters, paths, unity
    from limbex.kinds import enemy
    unity.set_unity_version(paths.game_data(game))
    cat = catalog.Catalog(catalog_path)
    enc = encounters.by_unit(catalog.load_static(cat, enemy.STATIC), catalog.load_loc(game, enemy.LOC_TABLES))
    return {u: {x["mode"] for x in v} for u, v in enc.items()}


def main(survey, game, catalog_path):
    rows = json.loads(Path(survey).read_text(encoding="utf-8-sig"))
    units, report = curate(rows, game_names(game), unit_modes(catalog_path, game))
    out = {"about": "Community claims from namu.wiki (collected 2026-12-19), one per survey row, matched to units by in-game "
                    "Korean name: role 최종보스 final_boss / 중간보스 mid_boss / 보스 boss / 일반 regular / 지원 support / 기믹 "
                    "mechanism (null: namu states no tier), designations, where, note, source. Supplementary: the game's "
                    "files decide which units exist; see docs/game-data-notes.md#enemy-data-model.",
           **{str(k): v for k, v in sorted(units.items())}}
    dst = ROOT / "limbex" / "curated" / "enemy_roles.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    rep = ROOT / "docs" / "enemy-roles-report.md"
    lines = [f"# namu.wiki enemy survey: match report", "", f"Generated by `tools/curate_enemy_roles.py`: {len(rows)} survey rows, "
             f"{len(rows) - len(report['unmatched'])} matched to {len(units)} units, {len(report['unmatched'])} unmatched, "
             f"{len(report['ambiguous'])} narrowed or left unattached by mode.", "", "## Unmatched (no unit with this Korean name)", "",
             "| Name | Role | Where | Note |", "|---|---|---|---|"]
    lines += [f"| {r.get('kr')} | {r.get('role') or ''} | {'; '.join(w.get('mode', '') + ' ' + (w.get('detail') or '') for w in r.get('where') or [])} "
              f"| {r.get('note') or ''} |" for r in report["unmatched"]]
    none = [a for a in report["ambiguous"] if not a["kept"]]
    narrowed = [a for a in report["ambiguous"] if a["kept"]]
    lines += ["", "## Attached to none (same name, but no candidate appears in the modes the claim names)", "",
              "| Name | Candidates | Source |", "|---|---|---|"]
    lines += [f"| {a['kr']} | {', '.join(map(str, a['candidates']))} | {a['source']} |" for a in none]
    lines += ["", "## Narrowed (same name on several units; the claim went only to those in its modes)", "",
              "| Name | Candidates | Kept |", "|---|---|---|"]
    lines += [f"| {a['kr']} | {', '.join(map(str, a['candidates']))} | {', '.join(map(str, a['kept']))} |" for a in narrowed]
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(units)} units, {len(report['unmatched'])} unmatched, {len(report['ambiguous'])} ambiguous -> {dst}, {rep}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
