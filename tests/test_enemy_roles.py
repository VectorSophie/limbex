import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def test_each_claim_keeps_its_own_role_and_encounter():
    """Mid-boss in Canto 8 and final boss in 8.5 stay two claims; nothing is collapsed to the higher tier."""
    import curate_enemy_roles as c
    rows = [{"kr": "취수야객", "role": "중간보스", "where": [{"mode": "스토리", "detail": "8장"}], "note": None, "source": "u1"},
            {"kr": "취수야객", "role": "최종보스", "where": [{"mode": "스토리", "detail": "8.5장"}], "note": "히든 보스", "source": "u2"}]
    units, report = c.curate(rows, {"취수야객": {101}}, {101: {"story"}})
    assert [(x["role"], x["where"][0]["detail"]) for x in units[101]] == [("mid_boss", "8장"), ("final_boss", "8.5장")]
    assert units[101][1]["designations"] == ["hidden_boss"] and units[101][0]["designations"] == []
    assert report == {"unmatched": [], "ambiguous": []}


def test_same_name_different_units_are_not_merged_blindly():
    """One Korean name, two unrelated units: keep the one whose game encounters fit the claim and report the choice;
    when nothing decides, attach to none and report it."""
    import curate_enemy_roles as c
    names = {"필립": {1, 2}, "곰": {3, 4}}
    modes = {1: {"mirror_dungeon"}, 2: {"story"}, 3: {"story"}, 4: {"story"}}
    rows = [{"kr": "필립", "role": "보스", "where": [{"mode": "거울 던전", "detail": "8"}], "note": None, "source": "u"},
            {"kr": "곰", "role": None, "where": [{"mode": "거울 던전", "detail": "x"}], "note": None, "source": "u"},
            {"kr": "없음", "role": "보스", "where": [], "note": None, "source": "u"}]
    units, report = c.curate(rows, names, modes)
    assert set(units) == {1}
    assert [(a["kr"], a["kept"]) for a in report["ambiguous"]] == [("필립", [1]), ("곰", [])]
    assert [r["kr"] for r in report["unmatched"]] == ["없음"]


def test_shipped_claims_parse():
    from limbex import curated
    claims = curated.load_links("enemy_roles")
    tiers = {"final_boss", "mid_boss", "boss", "regular", "support", "mechanism", None}
    assert claims and all(x["role"] in tiers and x["source"] for v in claims.values() for x in v)
