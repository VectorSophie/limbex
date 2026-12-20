import re

import pytest

from limbex import extras, identities, paths, spine
from limbex.sinners import SINNERS, pick


def test_pick():
    assert [s.key for s in pick("ishmael")] == ["ishmael"]
    assert [s.key for s in pick("8, 2")] == ["ishmael", "faust"]
    assert [s.key for s in pick("Hong Lu")] == ["honglu"]
    assert len(pick("all")) == 12
    with pytest.raises(ValueError):
        pick("dante")


def test_sinner_table():
    assert [s.nn for s in SINNERS] == [f"{i:02d}" for i in range(1, 13)]
    ish = pick("ishmael")[0]
    names = re.compile("(?i)" + ish.alt)
    assert names.search("10805_Ishmeal_FairyAppearance") and names.search("WindBladeIshmael")
    assert not names.search("tsukur_b1_fishmarket_3")  # the old "ishm" false positive


def test_paths(tmp_path):
    game = tmp_path / "Limbus Company"
    (game / "LimbusCompany_Data").mkdir(parents=True)
    assert not paths.game_ok(game)
    (game / "LimbusCompany_Data" / "globalgamemanagers").write_bytes(b"x")
    assert paths.game_ok(game) and paths.game_ok(game / "LimbusCompany_Data")
    cache = tmp_path / "ProjectMoon_LimbusCompany"
    assert not paths.cache_ok(cache)
    (cache / "a" / "b").mkdir(parents=True)
    (cache / "a" / "b" / "__data").write_bytes(b"x")
    assert paths.cache_ok(cache) and paths.find_cache(game) == cache  # copied next to the game folder


def test_steam_libraries(tmp_path):
    (tmp_path / "steamapps").mkdir()
    (tmp_path / "steamapps" / "libraryfolders.vdf").write_text('"0" { "path" "D:\\\\SteamLibrary" }')
    assert [str(p).replace("\\", "/") for p in paths.steam_libraries(tmp_path)][1] == "D:/SteamLibrary"


def test_plan_identities():
    ish = pick("ishmael")[0]
    rows = [("b1", 1, "GameObject", "x", "Assets/Resources_moved/Prefab/SD/Personality/10801_Ishmael_BaseAppearance.prefab"),
            ("b1", 2, "GameObject", "x", "Assets/Resources_moved/Prefab/SD/Personality/10802_Ishmael_RCorpAppearance.prefab"),
            ("b2", 3, "GameObject", "x", "Assets/Resources_moved/Prefab/SD/SEASON7/Update/10814_Ishmael_MiddleFinger_DiscipleAppearacne.prefab"),
            ("b2", 4, "GameObject", "x", "Assets/Resources_moved/Prefab/SD/Personality/Fools_10801_Ishmael_BaseAppearance.prefab"),
            ("b3", 5, "Sprite", "1080801", ""), ("b9", 6, "GameObject", "x", "Prefab/SD/Personality/10701_Heathcliff_BaseAppearance.prefab")]
    jobs = {j["id"]: j for j in identities.plan(rows, ish)}
    assert set(jobs) == {"10801", "10802", "10814"}
    assert jobs["10801"]["shared"] and not jobs["10814"]["shared"]
    assert jobs["10814"]["folder"] == "10814_MiddleFinger_Disciple"


def test_own_sheet_and_sprite_dir():
    job = {"id": "10813", "names": "(?i)Ishmael|Ishmeal|Ismael"}
    assert identities._own("10813_Ishmael_Hanafuda_SDAltas", job)
    assert identities._own("S2", job) and identities._own("SwordGroup_Common", job)
    assert not identities._own("CromerS5_SDAtlas", job) and not identities._own("New Sprite Atlas", job)
    hc = {"id": "10701", "names": "(?i)Heathcliff|Heathclif"}
    assert identities._own("Heathcliff_cp6_Base_atlas", hc)  # named after the sinner, not the id
    assert not identities._own("8099_MiddleFinger_Ricardo_MiddleFinger_Ricardo_SDAtlas", hc)
    assert identities._sprite_dir("skill5_1", "CromerS5_SDAtlas", False, "10808", True) == "other"
    assert identities._sprite_dir("skill1_1", None, False, "10813", True) == "other"     # Hanafuda's partner
    assert identities._sprite_dir("skill1_1", None, False, "10814", False) == "poses"    # no sheet of her own
    assert identities._sprite_dir("10813_gacksung", None, False, "10813", True) == "portraits/ut3"   # uptie 3 art
    assert identities._sprite_dir("10813_normal_info", None, False, "10813", True) == "portraits/ut1"
    assert identities._sprite_dir("1081301", None, False, "10813", True) == "portraits"


def test_route():
    assert extras._route("Assets/Resources_moved/Sprite/Unit/Profile/Ego/20801_awaken_profile.png", "sprites") == "ego/skill_icons"
    assert extras._route("Assets/Resources_moved/Buf/WindBladeIshmael.png", "sprites") == "status_icons"
    assert extras._route("", "spine") == "art/unpathed/spine"


def test_spine_shape_ignores_empty_default_skin():
    d = {"bones": [1, 2], "slots": [1], "skins": [{"name": "on", "attachments": {"a": {}}}], "animations": {"idle": {}}}
    e = dict(d, skins=[{"name": "default", "attachments": {}}] + d["skins"])
    assert spine.shape(d) == spine.shape(e)


def _fake_scan(path, lazy=True):
    return [(path, 1, "Sprite", "s", "")], [("cab-" + path[-12:-7], path)], []


def test_cli_index_reads_what_the_scanner_returns(tmp_path, monkeypatch):
    """The CLI's index.build (not the GUI's scheduled scan) broke when _scan started returning dependencies too."""
    from limbex import index
    for k in ("aa/11", "bb/22"):
        (tmp_path / "cache" / k).mkdir(parents=True); (tmp_path / "cache" / k / "__data").write_bytes(b"x")
    monkeypatch.setattr(index, "_scan", _fake_scan)
    rows, cabs = index.build(str(tmp_path / "cache"), str(tmp_path / "out"), "2022.3", 1, log=lambda *a: None)
    assert len(rows) == 2 and len(cabs) == 2 and all(v.endswith("__data") for v in cabs.values())
    assert index.build(str(tmp_path / "cache"), str(tmp_path / "out"), "2022.3", 1, log=lambda *a: None)[1] == cabs  # cached


def test_thumbnail_falls_back_to_the_profile_portrait():
    """The 4000xx event entries have no card art, only Unit/Profile/Normal/<id>_normal_profile: better than a blank."""
    from limbex.kinds import identity
    from limbex.kinds import Entity

    class DB:
        def select(self, type=None, name_glob=None):
            rows = {"400025_normal": [], "400025_normal_profile": [("b", 7, "Sprite", "400025_normal_profile",
                                                                       "Assets/Resources_moved/Sprite/Unit/Profile/Normal/400025_normal_profile.png")]}
            return rows.get(name_glob, [])
    assert identity.thumb_source(DB(), Entity("identity", "400025", {}, (), {})) == ("b", 7)


def test_april_fools_entries_get_their_own_season_marked_as_inferred():
    from limbex.kinds import identity
    static = {"personality": [{"id": 400025, "characterId": 1, "rank": 1, "season": 0}, {"id": 10101, "characterId": 1, "rank": 1, "season": 0}]}
    fool, base = identity.entities(static, {})
    assert fool.data["season"] == "april_fools" and fool.data["season_labels"]["en"] == "April Fools"
    assert "season" in fool.data["inferred"]  # the game files them under season 0 (Base): this grouping is limbex's
    assert base.data["season"] == 0 and "inferred" not in base.data
    assert dict((f.facet, f.value) for f in identity.facets(fool))["season"] == "april_fools"


def test_thumbnail_variants_ut1_and_ut3():
    """UT1 card art is <id>_normal, UT3 is <id>_gacksung; base identities have no UT3."""
    from limbex.kinds import identity
    from limbex.kinds import Entity
    rows = {f"10813_{v}": [("b", i, "Sprite", f"10813_{v}", f"Assets/Resources_moved/Sprite/UnitCgThumbnail/Default/10813_{v}.png")]
            for i, v in ((1, "normal"), (2, "gacksung"))}

    class DB:
        def select(self, type=None, name_glob=None):
            return rows.get(name_glob, [])
    e = Entity("identity", "10813", {}, (), {})
    assert identity.thumb_source(DB(), e) == ("b", 1) and identity.thumb_source(DB(), e, "ut3") == ("b", 2)
    assert identity.thumb_source(DB(), Entity("identity", "10101", {}, (), {}), "ut3") is None


def test_release_season_from_the_game_season_dates_and_general_from_its_dispenser():
    """season = release season for everyone (the game tags general identities 0 and two not at all); `general` = sold
    by the game's general dispenser (machine 0), so the UI can pull them into their own group on request."""
    from limbex.kinds import identity
    P = lambda i, s, d, **kw: dict(id=i, characterId=int(str(i)[1:3]), rank=3, season=s, updatedDate=d, **kw)  # noqa: E731
    static = {
        "personality": [P(10101, 0, 20230227, unitKeywordList=["BASE_APPEARANCE"]), P(10103, 1, 20230301),
                        P(10105, 0, 20230701), P(10311, None, 20250306), P(10813, 9107, 20251106), P(400025, 0, 20260326)],
        "season-info": [{"seasonId": 1, "endDate": "2023-05-31T21:00:00.000Z"},
                        {"seasonId": 2, "startDate": "2023-05-31T21:00:00.000Z", "endDate": "2024-10-09T21:00:00.000Z"},
                        {"seasonId": 5, "startDate": "2024-10-09T21:00:00.000Z", "endDate": "2099-12-31T14:59:59.999Z"}],
        "vending-machine": [{"id": 0, "groups": [{"contents": [{"type": "PERSONALITY", "id": 10105}, {"type": "PERSONALITY", "id": 10311}]}]}]}
    e = {x.key: x for x in identity.entities(static, {})}
    assert {k: e[k].data["season"] for k in e} == {"10101": 1, "10103": 1, "10105": 2, "10311": 5, "10813": 9107, "400025": "april_fools"}
    assert {k for k in e if e[k].data.get("general")} == {"10105", "10311"}
    assert "season" in e["10311"].data["inferred"] and "inferred" not in e["10103"].data
    split = lambda k: dict((f.facet, f.value) for f in identity.facets(e[k]))["season_split"]  # noqa: E731
    assert [split(k) for k in ("10105", "10311", "10103")] == ["general", "general", "1"]


def test_alternate_form_prefabs_are_planned_too():
    """Wild Hunt Heathcliff has a second SD prefab (the mounted form) the main one never references."""
    from limbex import identities
    from limbex.sinners import SINNERS
    rows = [("b1", 1, "GameObject", "x", "Assets/SD/Personality/10710_Heathclif_WHuntAppearance.prefab"),
            ("b2", 2, "GameObject", "y", "Assets/SD/Personality/10710_Heathclif_WHunt_RideAppearance.prefab")]
    jobs = identities.plan(rows, SINNERS[6], only_ids={"10710"})
    assert [(j["root"], j["folder"], j["bundle"]) for j in jobs] == [
        ("10710_Heathclif_WHuntAppearance", "10710_WHunt", "b1"),
        ("10710_Heathclif_WHunt_RideAppearance", "10710_WHunt/forms/Ride", "b2")]
    assert jobs[1]["form"] == "Ride" and "form" not in jobs[0]


def test_identity_motions_get_their_skill_names():
    from limbex.kinds import identity
    static = {"personality": [{"id": 10101, "characterId": 1, "rank": 1, "season": 1}],
              "skill": [{"id": 1010101, "skillData": [{"skillMotion": "S1"}, {"gaksungLevel": 2}]}, {"id": 1010103, "skillData": [{"skillMotion": "S3"}]},
                        {"id": 1020101, "skillData": [{"skillMotion": "S1"}]}]}
    loc = {"en": {"Skills": {1010101: {"levelList": [{"name": "Deflect"}]}, 1010103: {"levelList": [{"name": "Overbreathe"}]}}},
           "kr": {"Skills": {1010101: {"levelList": [{"name": "\ud758\ub824\ubcf4\ub0b4\uae30"}]}}}}
    (e,) = identity.entities(static, loc)
    assert e.data["motions"] == {"S1": {"en": "Deflect", "kr": "\ud758\ub824\ubcf4\ub0b4\uae30"}, "S3": {"en": "Overbreathe"}}


def test_audio_bank_categories_cover_story_voice_and_rpg_banks():
    """'1D101A'..'9D...' banks hold story voice lines (the 0.5 survey found 152 of them under Other); 'CP10-RPG-A'
    is the Canto 10 RPG layer."""
    from limbex.kinds import audio
    assert audio.category("1D101A") == "Story" and audio.category("9D306I2") == "Story"
    assert audio.category("CP10-RPG-A") == "RPG"
    assert audio.category("S648A") == "Story" and audio.category("E302B") == "Event" and audio.category("Master") == "Other"
