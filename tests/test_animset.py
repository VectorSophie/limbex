from limbex import animset


def _tl(*groups):
    """A timeline read with one clip per (group, bound) track."""
    return {"name": "t", "duration": 1.0, "tracks": [
        {"type": "AnimationTrack", "name": g, "group": g, "bound": b, "clips": [{"start": 0, "duration": 1}]} for g, b in groups]}


def _picks(reads):
    return {b["variant"]: sorted(b["groups"]) for b in animset.branches(reads)}


def test_groups_driving_the_same_object_are_alternatives_and_layers_always_play():
    reads = [_tl(("promotion_Before/back", "SkillMaps"), ("promotion_After/back", "SkillMaps"), ("front", "A"), ("back", "B"))]
    assert _picks(reads) == {"promotion_Before": ["back", "front", "promotion_Before"],
                             "promotion_After": ["back", "front", "promotion_After"]}


def test_sharing_only_a_camera_object_does_not_make_groups_exclusive():
    assert _picks([_tl(("Once", "Cam/Skill Camera"), ("Multi", "Cam/Skill Camera"), ("Once", "P"), ("Multi", "P"))]).keys() == {"Once", "Multi"}
    assert len(animset.branches([_tl(("front", "Skill Camera/Toon_Impact"), ("back", "Skill Camera/Toon_Impact"))])) == 1


def test_numeric_and_stem_families_choose_one_member():
    assert _picks([_tl(("0", "X"), ("1", "Y"))]).keys() == {"0", "1"}
    assert _picks([_tl(("UnitID_10316", ""), ("UnitID_11017", ""))]).keys() == {"UnitID_10316", "UnitID_11017"}
    assert list(_picks([_tl(("Upgrade", ""), ("Normal", ""))])) == ["Normal", "Upgrade"]  # base first


def test_unknown_sibling_branches_are_exposed_separately_and_a_lone_one_just_plays():
    assert _picks([_tl(("B", ""), ("R", ""), ("Y", ""))]).keys() == {"B", "R", "Y"}
    assert _picks([_tl(("MagicCircle", "M"))]) == {None: ["MagicCircle"]}


def test_lone_conditions_toggle_and_combine_with_choices():
    keys = set(_picks([_tl(("add_1", ""), ("add_2", ""), ("isErode", ""))]))
    assert keys == {"add_1 · isErode", "add_1 · !isErode", "add_2 · isErode", "add_2 · !isErode"}


def test_unknown_groups_in_different_coins_are_sequential_not_alternatives():
    assert _picks([_tl(("S1", "")), _tl(("S2", ""))]) == {None: ["S1", "S2"]}


def test_each_branch_names_its_choice_per_parameter():
    b = animset.branches([_tl(("add_1", ""), ("add_2", ""), ("isErode", ""))])
    assert [x["choice"] for x in b][:2] == [["add_1", "isErode"], ["add_1", "!isErode"]]
    assert [(p["name"], p["values"]) for p in animset.branch_params(b)] == [("add", ["add_1", "add_2"]), ("iserode", ["isErode", "!isErode"])]


def test_groups_that_only_carry_markers_are_branches_too():
    """Ahab S3's KnockBack_true / _false hold only marker tracks (stun timing, relative vs to-target moves)."""
    t = {"name": "t", "duration": 1.0, "tracks": [
        {"type": "CharacterAppearanceTimelineTrack", "name": "a", "group": "KnockBack_true", "bound": None, "clips": [], "markers": [{"time": 0, "type": "Stun"}]},
        {"type": "CharacterAppearanceTimelineTrack", "name": "b", "group": "KnockBack_false", "bound": None, "clips": [], "markers": [{"time": 1, "type": "Stun"}]}]}
    assert {b["variant"] for b in animset.branches([t])} == {"KnockBack_false", "KnockBack_true"}


def test_muted_groups_stay_branches():
    """The asset's mute flag isn't 'unused': Index Yi Sang's Sizzling Wound S3 (group 1) is authored all muted and the
    game unmutes it in code."""
    reads = [_tl(("0", "X"), ("1", "Y"))]
    for tr in reads[0]["tracks"]:
        tr["muted"] = tr["group"] == "1"
    assert {b["variant"] for b in animset.branches(reads)} == {"0", "1"}
    assert animset._plays(reads[0]["tracks"][1], {"1"})


def test_parameters_say_how_they_were_inferred_and_which_values_are_muted():
    obj = animset.branches([_tl(("promotion_Before/back", "Maps"), ("promotion_After/back", "Maps"))])[0]["params"][0]
    unk = animset.branches([_tl(("B", ""), ("R", ""))])[0]["params"][0]
    cond = animset.branches([_tl(("isErode", ""))])[0]["params"][0]
    fam = animset.branches([_tl(("0", "X"), ("1", "Y"))])
    assert (obj["basis"], unk["basis"], cond["basis"], fam[0]["params"][0]["basis"]) == ("object", "unknown", "condition", "family")
    reads = [_tl(("0", "X"), ("1", "Y"))]
    for tr in reads[0]["tracks"]:
        tr["muted"] = tr["group"] == "1"
    assert animset.branches(reads)[0]["params"][0]["muted"] == ["1"]  # authored muted: maybe an unused take
