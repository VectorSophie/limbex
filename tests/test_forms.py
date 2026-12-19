"""Grouping an enemy's prefabs by evidence in the data: phase prefabs, transformations, mode copies and companion
units (actors, summons, mechanisms); nothing linked on a name alone unless the name says it (phase / form suffix)."""
from limbex.kinds import _forms

APPS = ["8390_RealDon_1pAppearance", "8410_RealDon_2pAppearance", "8403_RealDon_Car_BarberAppearance",
        "8049_DongLang_1pAppearance", "8049_DongLang_2pAppearance", "8049_DongLang_3pAppearance", "8050_DongLang_AwakenAppearance",
        "8056_DongLang_TreeAppearance", "8105_AhabAppearance", "8106_Ahab_AwakenAppearance", "8582_Ahab_Awaken_MirrorAppearance",
        "8106_MobiDick_HeartAppearance", "1485_WarderAppearance", "1486_Warder_2pAppearance", "1487_Warder_3pAppearance",
        "1528_Warder_Candle_BAppearance", "1322_Pinky_FatherAppearance", "1322_Pinky_Father2pAppearance",
        "1327_MiddleFinger_fatherAppearance", "1327_MiddleFinger_father_Phase4Appearance", "8099_MiddleFinger_Ricardo_2Appearance",
        "8027_Wolf_ErosionAppearance"]
# app -> its units' places in the boss's stages: who stands beside whom (from limbex.encounters)
TOGETHER = {("8403_RealDon_Car_BarberAppearance", "8390_RealDon_1pAppearance"): {"hidden"},
            ("8056_DongLang_TreeAppearance", "8049_DongLang_1pAppearance"): {"main"},
}


def rel(groups, app):
    for base, ms in groups.items():
        for m in ms:
            if m["appearance"] == app:
                return base, m["relation"], m.get("phase")
    return None


def test_phase_prefabs_group_under_their_first_phase():
    g = _forms.group(APPS, TOGETHER)
    assert rel(g, "8410_RealDon_2pAppearance") == ("8390_RealDon_1pAppearance", "phase", 2)
    assert rel(g, "8390_RealDon_1pAppearance") == ("8390_RealDon_1pAppearance", "base", 1)
    assert [rel(g, f"8049_DongLang_{n}pAppearance")[1:] for n in (1, 2, 3)] == [("base", 1), ("phase", 2), ("phase", 3)]
    assert rel(g, "1487_Warder_3pAppearance") == ("1485_WarderAppearance", "phase", 3)
    assert rel(g, "1485_WarderAppearance") == ("1485_WarderAppearance", "base", 1)
    assert rel(g, "1322_Pinky_Father2pAppearance")[1:] == ("phase", 2)
    assert rel(g, "1327_MiddleFinger_father_Phase4Appearance") == ("1327_MiddleFinger_fatherAppearance", "phase", 4)


def test_transformations_and_mode_copies_are_forms_of_the_base():
    g = _forms.group(APPS, TOGETHER)
    assert rel(g, "8106_Ahab_AwakenAppearance")[:2] == ("8105_AhabAppearance", "transformation")
    assert rel(g, "8582_Ahab_Awaken_MirrorAppearance")[:2] == ("8105_AhabAppearance", "mode_copy")
    assert rel(g, "8050_DongLang_AwakenAppearance")[:2] == ("8049_DongLang_1pAppearance", "transformation")
    assert rel(g, "8027_Wolf_ErosionAppearance") is None  # no base prefab to be a form of: stays alone


def test_companions_need_stage_evidence_and_take_their_place_as_relation():
    g = _forms.group(APPS, TOGETHER)
    assert rel(g, "8403_RealDon_Car_BarberAppearance")[:2] == ("8390_RealDon_1pAppearance", "mechanism")  # only ever hidden there
    assert rel(g, "8056_DongLang_TreeAppearance")[:2] == ("8049_DongLang_1pAppearance", "actor")
    # same appearance id as the Awaken form, but spawned by script (in no stage): linked, its role left open
    assert rel(g, "8106_MobiDick_HeartAppearance")[:2] == ("8105_AhabAppearance", "component")
    assert rel(g, "1528_Warder_Candle_BAppearance") is None  # a name alone isn't evidence
    assert rel(g, "8099_MiddleFinger_Ricardo_2Appearance") is None


def test_the_games_phase_chain_links_phase_prefabs_whatever_their_names():
    """phaseIDList (unit ids per phase) mapped to appearances: distinct prefabs are model phases, confirmed or added;
    the same prefab repeated is a skill-only phase and isn't a form."""
    chains = [["1485_WarderAppearance", "1486_Warder_2pAppearance", "1487_Warder_3pAppearance", "1487_Warder_3pAppearance"],
              ["1514_GrayAppearance", "1515_RedAppearance"], ["8106_Ahab_AwakenAppearance"] * 3]
    g = _forms.group(APPS + ["1514_GrayAppearance", "1515_RedAppearance"], TOGETHER, chains)
    w3 = next(m for m in g["1485_WarderAppearance"] if m["appearance"] == "1487_Warder_3pAppearance")
    assert w3["phase"] == 3 and "phaseIDList" in w3["evidence"]
    assert rel(g, "1515_RedAppearance") == ("1514_GrayAppearance", "phase", 2)
    assert rel(g, "8106_Ahab_AwakenAppearance")[:2] == ("8105_AhabAppearance", "transformation")


def test_numbered_versions_of_a_prefab_are_versions_not_companions():
    g = _forms.group(["90126_Butler_W_1Appearance", "90126_Butler_W_1_v1Appearance"], {})
    assert rel(g, "90126_Butler_W_1_v1Appearance") == ("90126_Butler_W_1Appearance", "version", None)
