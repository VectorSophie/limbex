import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_import_keeps_the_highest_tier_and_every_source(tmp_path):
    """Two namu entries hitting one unit: final boss beats mid-boss, both places and notes are kept."""
    sys.path.insert(0, str(ROOT / "tools"))
    import curate_enemy_roles as c
    names = {"취수야객": {101}, "스타벅": {202}}
    rows = [{"kr": "취수야객", "role": "중간보스", "where": [{"mode": "스토리", "detail": "8장"}], "note": None, "source": "u1"},
            {"kr": "취수야객", "role": "최종보스", "where": [{"mode": "스토리", "detail": "8.5장"}], "note": "x", "source": "u2"},
            {"kr": "스타벅", "role": "중간보스", "where": [], "note": None, "source": "u3"},
            {"kr": "없는 이름", "role": "보스", "where": [], "note": None, "source": "u4"}]
    units, unmatched = c.curate(rows, names)
    assert units["101"]["role"] == "final_boss" and [w["detail"] for w in units["101"]["where"]] == ["8장", "8.5장"]
    assert units["101"]["sources"] == ["u1", "u2"] and units["202"]["role"] == "mid_boss"
    assert [r["kr"] for r in unmatched] == ["없는 이름"]


def test_shipped_enemy_roles_parse():
    from limbex import curated
    roles = curated.load_links("enemy_roles")
    assert roles and all(v["role"] in ("final_boss", "mid_boss", "boss", "regular", "support", "mechanism", None) for v in roles.values())
