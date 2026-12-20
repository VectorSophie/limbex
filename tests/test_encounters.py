from limbex import encounters


def stage(i, units, sub=(), stype="Abnormality", **kw):
    return dict({"id": i, "stageType": stype, "waveList": [{"unitList": [dict(unitID=u, unitCount=1, **({"isHide": True} if h else {}))
                                                                        for u, h in units],
                                                           "subUnitList": [{"unitID": u, "unitCount": 1} for u in sub]}]}, **kw)


STATIC = {
    "part": [{"id": 1, "subchapterList": [{"id": 105, "subChapterNumber": "5", "stageNodeList": [{"stageId": 10532}, {"stageId": 10501}]}]},
             {"id": 91, "subchapterList": [{"id": 9106, "subChapterNumber": None, "stageNodeList": [{"stageId": 910601}]}]}],
    "battle-story": [dict(stage(10532, [(8104, False), (8106, True)], sub=[90098], includeBoss=1), waveList=[
        dict(stage(0, [(8104, False), (8106, True)], sub=[90098])["waveList"][0], bgmList=["Battle_Cp5_MiddleBossBattle", "Battle_Normal_1"])]), stage(10501, [(90098, False)], stype="Normal"),
                     stage(910601, [(1306, False)])],
    "battle-ab": [stage(10532, [(8390, False)])],  # same id as a battle-story stage: the node plays both
    "mirrordungeon-theme-floor": [{"id": 3001, "uiConfigs": {"showBossIds": [8104]}, "mapGenOption": {"bossPool": [2070401], "battlePool": [2070101], "hardBattlePool": [2070201]}}],
    "battle-mirrordungeon": [stage(2070401, [(8104, False), (8105, False)]), stage(2070101, [(90098, False)], stype="Normal"), stage(2070201, [(1306, False)])],
    "railway-dungeon": [{"id": 2, "uiConfig": {"railwayLineNumber": 2}, "bossUnitIdList": [8901],
                         "sector": [{"nodeId": 1, "stageId": 20101}, {"nodeId": 9, "stageId": 20109, "isBossNode": True}]}],
    "battle-railway-dungeon": [stage(20101, [(8801, False)]), stage(20109, [(8901, False), (8902, False)])],
    "boss-raid": [{"id": 10003, "difficulties": [{"difficulty": "NORMAL", "stageId": 912720, "uiConfigs": {"mainUnitId": 5012}}]}],
    "battle-bossraid": [stage(912720, [(5012, False), (5017, True)])],
    "schema-craft": [{"finalBossList": [{"key": "RICARDO", "enemySetId": "F1B02"}]}],
    "schema-craft-enemy-set": [{"id": "F1N01", "floor": 1, "enemies": [{"unitId": 99022}]}, {"id": "F1E01", "floor": 1, "enemies": [{"unitId": 99030}]},
                               {"id": "F1B02", "floor": 5, "label": "리카르도", "enemies": [{"unitId": 6005, "name": "리카르도"}, {"unitId": 1254, "name": "든든한 작은 아우"}],
                                "summons": [{"unitId": 1255}]}, {"id": "F5B85", "floor": 6, "enemies": [{"unitId": 6006}]}],
}
LOC = {"en": {"UnlockCode": {105: {"openCondition": "Clear Canto 5"}, 9106: {"relatedChapterText": "The 2nd Walpurgis Night"}},
              "MirrorDungeonTheme": {3001: {"name": "Pack of Ages"}}}}


def roles(enc, unit):
    return sorted({(e["mode"], e["role"] or "-", e["place"]) for e in enc.get(unit, [])})


def test_roles_keep_their_encounter_and_come_only_from_what_the_data_marks():
    enc = encounters.by_unit(STATIC, LOC)
    assert roles(enc, 8104) == [("mirror_dungeon", "boss", "main"), ("story", "boss", "main")]  # boss stage / floor boss pool
    assert roles(enc, 8106) == [("story", "boss", "hidden")]  # a hidden unit in a boss stage: its place says mechanism
    assert roles(enc, 90098) == [("mirror_dungeon", "-", "main"), ("story", "-", "main"), ("story", "boss", "reinforcement")]
    assert roles(enc, 1306) == [("mirror_dungeon", "elite", "main"), ("walpurgis", "-", "main")]
    assert roles(enc, 8901) == [("railway", "boss", "main")] and roles(enc, 8801) == [("railway", "-", "main")]
    assert roles(enc, 5012) == [("reflectrial", "boss", "main")] and roles(enc, 5017) == [("reflectrial", "boss", "hidden")]
    assert roles(enc, 99030) == [("schemacraft", "elite", "main")] and roles(enc, 6005) == [("schemacraft", "final_boss", "main")]
    assert roles(enc, 8390) == [("story", "-", "main")]  # includeBoss sits on the battle-story twin only
    assert roles(enc, 99022) == [("schemacraft", "-", "main")] and roles(enc, 6006) == [("schemacraft", "boss", "main")]


def test_encounters_name_their_context():
    enc = encounters.by_unit(STATIC, LOC)
    ctx = {e["mode"]: e["context"] for e in enc[8104]}
    assert ctx == {"story": "Canto 5", "mirror_dungeon": "Pack of Ages"}
    assert {e["context"] for e in enc[1306]} == {"The 2nd Walpurgis Night", "Pack of Ages"}
    assert enc[8901][0]["context"] == "Line 2" and enc[6005][0]["context"] == "Floor 5"


def test_the_named_boss_is_told_apart_from_the_rest_of_a_boss_fight():
    """Theme packs (showBossIds), Railway lines (bossUnitIdList) and raids (mainUnitId) name their bosses; other units
    in those fights share the encounter's tier but aren't featured. Where nothing names them, featured is None."""
    enc = encounters.by_unit(STATIC, LOC)
    feat = {u: {(e["mode"], e["featured"]) for e in enc[u] if e["role"]} for u in (8104, 8105, 8901, 8902, 5012, 5017)}
    assert feat[8104] == {("mirror_dungeon", True), ("story", None)} and feat[8105] == {("mirror_dungeon", False)}
    assert feat[8901] == {("railway", True)} and feat[8902] == {("railway", False)}
    assert feat[5012] == {("reflectrial", True)} and feat[5017] == {("reflectrial", False)}


def test_schemacraft_labels_name_the_featured_units_and_summons_have_their_place():
    enc = encounters.by_unit(STATIC, LOC)
    assert [(e["role"], e["featured"], e["place"]) for e in enc[6005]] == [("final_boss", True, "main")]
    assert [(e["role"], e["featured"], e["place"]) for e in enc[1254]] == [("final_boss", False, "main")]
    assert [(e["role"], e["place"]) for e in enc[1255]] == [("final_boss", "summon")]


def test_boss_music_is_kept_as_evidence():
    enc = encounters.by_unit(STATIC, LOC)
    assert {tuple(e["bgm"]) for e in enc[8104] if e["mode"] == "story"} == {("Battle_Cp5_MiddleBossBattle",)}


def test_hidden_copies_of_a_unit_on_the_field_are_reserves_not_mechanisms():
    st = {"battle-mirrordungeon": [stage(9, [(7, False), (7, True), (8, True)])],
          "mirrordungeon-theme-floor": [{"id": 1, "mapGenOption": {"battlePool": [9]}}]}
    enc = encounters.by_unit(st, {})
    assert sorted(e["place"] for e in enc[7]) == ["main", "reserve"] and [e["place"] for e in enc[8]] == ["hidden"]


def test_mirror_dungeon_elites_are_marked_inferred():
    """The hard pools aren't labelled elite anywhere in the data: rows say so, unlike roles the data states."""
    enc = encounters.by_unit(STATIC, LOC)
    assert {e["basis"] for e in enc[1306] if e["role"] == "elite"} == {"inferred"}
    assert {e["basis"] for e in enc[8104] if e["role"] == "boss"} == {"game"}


def test_support_units_join_stages_through_the_assistant_list():
    st = {"battle-mirrordungeon": [{"id": 9, "stageType": "Normal", "waveList": [{"unitList": [{"unitID": 7}], "assistantUnitList": [{"unitID": 400012}]}]}],
          "mirrordungeon-theme-floor": [{"id": 1, "mapGenOption": {"battlePool": [9]}}]}
    assert [e["place"] for e in encounters.by_unit(st, {})[400012]] == ["support"]


def test_stages_no_current_pack_or_line_lists_still_count_for_their_mode():
    """Rotated-out Mirror Dungeon packs and old Railway lines leave stages nothing references: their units still fight
    in that mode, under "Unlisted stage", with no role."""
    st = {"battle-mirrordungeon": [stage(5, [(70, False)])], "battle-railway-dungeon": [stage(6, [(71, False)])]}
    enc = encounters.by_unit(st, {})
    assert roles(enc, 70) == [("mirror_dungeon", "-", "main")] and enc[70][0]["context"] == "Unlisted stage"
    assert roles(enc, 71) == [("railway", "-", "main")]


def test_backup_units_from_the_support_list_count_too():
    st = {"battle-mirrordungeon": [{"id": 9, "stageType": "Normal", "waveList": [{"unitList": [{"unitID": 7}], "supportUnitList": [{"unitID": 8286}]}]}]}
    assert [e["place"] for e in encounters.by_unit(st, {})[8286]] == ["backup"]


def test_rows_record_the_stage_table_because_ids_repeat_across_tables():
    enc = encounters.by_unit(STATIC, LOC)
    tables = {(e["mode"], e["table"]) for rows in enc.values() for e in rows}
    assert ("story", "battle-story") in tables and ("story", "battle-ab") in tables and ("mirror_dungeon", "battle-mirrordungeon") in tables
    assert ("schemacraft", "schema-craft-enemy-set") in tables


def test_an_event_without_unlock_text_is_named_by_its_chapter_title():
    """Pilgrimage of Compassion (the collaboration, 9120) has no UnlockCode text, only StageChapterText
    chapter_<region>_9120 with its title: stages read under that name, not a code."""
    static = {"part": [{"id": 91, "subchapterList": [{"id": 9120, "subChapterNumber": "LC-PC", "stageNodeList": []}]}]}
    loc = {"en": {"StageChapterText": {"chapter_h_9120": {"chaptertitle": "Pilgrimage of Compassion"}}}}
    assert encounters.chapters(static, loc)[9120] == ("event", "Pilgrimage of Compassion")
