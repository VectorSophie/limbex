from limbex import characters

NAMES = {"뫼르소": {"en": "Meursault", "kr": "뫼르소", "jp": "ムルソー"}, "크로머언니": {"en": "Kromer", "kr": "크로머", "jp": "クローマー"},
         "히스클리프": {"en": "Heathcliff", "kr": "히스클리프", "jp": "ヒースクリフ"}, "돈키호테": {"en": "Don Quixote", "kr": "돈키호테", "jp": "ドンキホーテ"},
         "아틀라스": {"en": "Atlas", "kr": "아틀라스", "jp": "アトラス"}}


def test_finds_the_character_an_asset_is_named_after():
    c = characters.Characters(NAMES)
    assert c.find("Meursault_Cassetti_S1")["en"] == "Meursault"
    assert c.find("CromerS5_SDAtlas")["en"] == "Kromer"           # the game's own spelling differs by a letter
    assert c.find("DonQuixote_Skill2")["en"] == "Don Quixote"
    assert c.find("10813_Ishmael_Hanafuda_SDAltas") is None       # her own sheet
    assert c.find("New Sprite Atlas") is None                     # words later in the name don't count
    assert c.find("S3") is None and c.find("") is None and c.find(None) is None


def test_her_own_names_are_never_a_partner_even_misspelled():
    c = characters.Characters(NAMES)
    assert c.find("Heathclif_S1", exclude=["Heathcliff"]) is None
    assert c.find("Heathclif_S1")["en"] == "Heathcliff"


def test_from_loc_tables_merges_languages():
    loc = {"en": {"ScenarioModelCodes": {"뫼르소": {"id": "뫼르소", "name": "Meursault"}}},
           "kr": {"ScenarioModelCodes": {"뫼르소": {"id": "뫼르소", "name": "뫼르소"}}}}
    c = characters.Characters.from_loc(loc)
    assert c.find("Meursault_S1") == {"en": "Meursault", "kr": "뫼르소"}


def test_a_name_that_mentions_her_is_hers():
    c = characters.Characters(dict(NAMES, 부페={"en": "Buffet"}))
    assert c.find("buffet_sinclair_idle", exclude=["Sinclair"]) is None
    assert c.find("buffet_sinclair_idle")["en"] == "Buffet"


def test_classify_sprites_into_owner_partner_shared():
    from limbex.identities import classify
    c, me = characters.Characters(NAMES), ["Ishmael", "Ahab"]
    assert classify("10808_Ishmael_Ahab_SDAtlas", {"Ishmael_S1"}, True, c, me) == ("owns", None)
    assert classify("CromerS5_SDAtlas", {"nail_attack"}, False, c, me) == ("partner", NAMES["크로머언니"])
    assert classify(None, {"Meursault_Cassetti_S1", "Meursault_Cassetti_S2"}, False, c, me) == ("partner", NAMES["뫼르소"])
    assert classify(None, {"Meursault_Cassetti_S1", "Ishmael_S1"}, False, c, me) == ("owns", None)  # drawn in her own clip too
    assert classify("Base_Common", {"Heathclif_S1"}, False, c, ["Heathcliff"]) == ("shared", None)
    assert classify(None, {"Heathclif_S1"}, False, c, ["Heathcliff"]) == ("owns", None)
    assert classify(None, (), False, c, me) == ("owns", None)


def test_explain_gives_the_evidence_and_flags_mixed_clips():
    from limbex.identities import explain
    c, me = characters.Characters(NAMES), ["Ishmael"]
    assert explain("CromerS5_SDAtlas", {"nail_attack"}, False, c, me) == ("partner", NAMES["크로머언니"], {"sheet": "CromerS5_SDAtlas"}, False)
    r = explain(None, {"Meursault_Cassetti_S1", "Ishmael_S1"}, False, c, me)
    assert r[0] == "owns" and r[3] is True  # some clips name another character: worth a look
    assert explain(None, {"Meursault_Cassetti_S1"}, False, c, me)[2] == {"clips": ["Meursault_Cassetti_S1"]}


def test_spelling_tolerance_only_for_long_single_words():
    c = characters.Characters(dict(NAMES, a={"en": "Pilot"}, b={"en": "Mother"}, d={"en": "Palette"}, e={"en": "Pamela"}))
    assert c.find("Pivot_Root") is None and c.find("Other_Effect") is None and c.find("F_Palette") is None
    assert c.find("Pamely_S1")["en"] == "Pamela" and c.find("CromerS5_SDAtlas")["en"] == "Kromer"


def test_a_sheet_named_with_an_identity_id_is_decided_by_that_id():
    from limbex.identities import explain
    c = characters.Characters(NAMES)
    r = explain("10707_Heathclif_Queequeg_SDAtlas", (), False, c, ["Ishmael"], sinners={"07": NAMES["히스클리프"], "08": {"en": "Ishmael"}})
    assert r[:2] == ("partner", NAMES["히스클리프"]) and r[2] == {"sheet": "10707_Heathclif_Queequeg_SDAtlas", "identity": "10707"}
    # her own sinner's other identity: borrowed art, not a partner
    assert explain("10813_Ishmael_Hanafuda_SDAltas", (), False, c, ["Ishmael"], sinners={"08": {"en": "Ishmael"}}, nn="08")[0] == "shared"
