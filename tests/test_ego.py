from limbex.kinds import ego, Entity

STATIC = {"ego": [{"id": 20101, "characterId": 1, "egoType": "ZAYIN", "season": 0, "updatedDate": 20230227,
                   "awakeningSkillId": 2010111, "corrosionSkillId": 2010121},
                  {"id": 20111, "characterId": 1, "egoType": "WAW", "season": 8000, "updatedDate": 20250101}],
          "season-info": [{"seasonId": 1, "endDate": "2023-05-31T21:00:00.000Z"}]}
LOC = {"en": {"Egos": {20101: {"name": "Crow\u2019s Eye View", "desc": "Yi Sang\u2019s Base E.G.O"}}},
       "kr": {"Egos": {20101: {"name": "\uc624\uac10\ub3c4"}}}}


def test_ego_entities_and_facets():
    a, b = ego.entities(STATIC, LOC)
    assert a.key == "20101" and a.names == {"en": "Crow\u2019s Eye View", "kr": "\uc624\uac10\ub3c4"}
    f = {x.facet: x for x in ego.facets(a)}
    assert f["sinner"].value == "1" and f["risk"].value == "ZAYIN" and f["season"].value == "1"  # base: launch season
    assert {x.facet: x.value for x in ego.facets(b)}["season"] == "8000"                          # collaboration
    assert ego.FACETS == ("sinner", "season", "risk", "abnormality", "event")


def test_ego_card_art_awaken_and_corrosion():
    rows = {f"20101_{s}": [("b", i, "Sprite", f"20101_{s}", f"Assets/Resources_moved/Sprite/Unit/EgoCG/20101_{s}.png")]
            for i, s in ((1, "cg"), (2, "e_cg"))}

    class DB:
        def select(self, type=None, name_glob=None, container_glob=None):
            return rows.get(name_glob, [])
    e = Entity("ego", "20101", {}, (), {})
    assert ego.thumb_source(DB(), e) == ("b", 1) and ego.thumb_source(DB(), e, "ut3") == ("b", 2)
