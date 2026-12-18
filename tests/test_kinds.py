from limbex import identities, kinds
from limbex.sinners import pick

STATIC = {"personality": [{"id": 10813, "characterId": 8, "rank": 3, "season": 9107,
                           "associationList": ["JEONG"], "unitKeywordList": ["SMALL", "FAMILY_GA_CANCELED"]}]}
LOC = {
    "en": {"Personalities": {10813: {"id": 10813, "title": "Jeong's Office Rep", "name": "Ishmael"}},
           "UnitKeyword": {"UnitKeyword_JEONG": {"content": "Jeong's Office"},
                           "UnitKeyword_FAMILY_GA_CANCELED": {"content": "<color=#7d7d7d><s>Ga Family</s></color>"}}},
    "kr": {"Personalities": {10813: {"id": 10813, "title": "정사무소\n대표", "name": "이스마엘"}},
           "UnitKeyword": {"UnitKeyword_JEONG": {"content": "정사무소"}}},
}


def test_registry_has_identity():
    assert "identity" in kinds.REGISTRY and kinds.get("identity").KIND == "identity"


def test_identity_entities_from_static():
    mod = kinds.get("identity")
    (e,) = mod.entities(STATIC, LOC)
    assert e.kind == "identity" and e.key == "10813"
    assert e.names == {"en": "Jeong's Office Rep", "kr": "정사무소 대표"}
    fs = {(f.facet, f.value, f.source) for f in mod.facets(e)}
    assert {("sinner", "8", "game"), ("season", "9107", "game"), ("association", "JEONG", "game")} <= fs
    assert not any(v == "SMALL" for _, v, _ in fs)
    labels = {f.value: f.labels for f in mod.facets(e)}
    assert labels["JEONG"] == {"en": "Jeong's Office", "kr": "정사무소"}
    assert labels["FAMILY_GA_CANCELED"]["en"] == "Ga Family (legacy)"


def test_unlisted_season():
    st = {"personality": [dict(STATIC["personality"][0], season=None)]}
    (e,) = kinds.get("identity").entities(st, LOC)
    assert ("season", "unlisted") in {(f.facet, f.value) for f in kinds.get("identity").facets(e)}


def test_plain_rich_text():
    assert kinds.plain("<color=#7d7d7d><s>Ga</s></color>") == ("Ga", True)
    assert kinds.plain("Jeong") == ("Jeong", False)


def test_plan_only_ids():
    ish = pick("ishmael")[0]
    rows = [("b1", 1, "GameObject", "x", "Assets/Resources_moved/Prefab/SD/Personality/10801_Ishmael_BaseAppearance.prefab"),
            ("b1", 2, "GameObject", "x", "Assets/Resources_moved/Prefab/SD/Personality/10802_Ishmael_RCorpAppearance.prefab")]
    assert [j["id"] for j in identities.plan(rows, ish, only_ids={"10801"})] == ["10801"]


def test_plan_identity_outside_the_1nnxx_scheme():
    """Event identities (e.g. 400032 Cheery Chickies Sinnerling) don't use 1<nn><xx> ids."""
    ish = pick("ishmael")[0]
    rows = [("b1", 1, "GameObject", "x", "Assets/Resources_moved/Prefab/SD/Personality/400032_Ishmael_KidAppearance.prefab"),
            ("b2", 2, "Sprite", "40003201", "")]
    (j,) = identities.plan(rows, ish, only_ids={"400032"})
    assert j["folder"] == "400032_Kid" and j["icons"] == [("b2", 2)]


def test_jp_labels_from_the_game():
    loc = {**LOC, "jp": {"Personalities": {10813: {"id": 10813, "title": "定事務所 代表"}},
                         "Characters": {8: {"id": 8, "name": "イシュメール"}},
                         "UnitKeyword": {"UnitKeyword_JEONG": {"content": "定事務所"}}},
           "en": {**LOC["en"], "Characters": {8: {"id": 8, "name": "Ishmael"}}}}
    mod = kinds.get("identity")
    (e,) = mod.entities(STATIC, loc)
    labels = {(f.facet, f.value): f.labels for f in mod.facets(e)}
    assert labels[("sinner", "8")]["jp"] == "イシュメール" and labels[("sinner", "8")]["en"] == "Ishmael"
    assert labels[("association", "JEONG")]["jp"] == "定事務所"
    assert labels[("season", "9107")]["jp"] == "ヴァルプルギスの夜 7"
    assert "jp" not in labels[("trait", "FAMILY_GA_CANCELED")]  # no JP text: the app falls back to English, not the raw key


def test_a_first_index_already_knows_the_game_for_kinds_that_read_it(tmp_path, monkeypatch):
    """Audio lists the install's sound banks: the game folder must be known during the first entity build."""
    from limbex import catalog, kinds, paths
    from limbex.kinds import audio
    banks = tmp_path / "banks"; banks.mkdir()
    (banks / "BGM_Title.bank").write_bytes(b"x"); (banks / "BGM_Title.assets.bank").write_bytes(b"y")
    monkeypatch.setattr(paths, "bank_dirs", lambda game: [banks])
    monkeypatch.setattr(kinds, "REGISTRY", {"audio": audio})
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    catalog.rebuild_entities(cat, str(tmp_path / "game"))
    assert [e["key"] for e in cat.query("audio", {})] == ["BGM_Title"]
