from limbex import events

FILES = [("enemy", "enemy-pilgrimage"), ("dungeon", "dungeon-pilgrimage"), ("battle-story", "storybattle-pilgrimage-normal"),
         ("dungeonMap", "dungeonMap-pilgrimage-hard"), ("buff", "buff-enemy-a1c5p1"), ("enemy", "enemy-a1c5p1"), ("skill", "skill-a1c5p1"),
         ("battle-mirrordungeon", "battle-mirrordungeon-mirrordungeon-battle5-0"), ("ego", "ego-3"), ("gacha", "gacha-3"), ("x", "x-3"),
         ("enemy", "enemy"), ("dungeon", "dungeon-tkt-re"), ("enemy", "enemy-tkt"), ("buff", "buff-tkt")]


def test_release_codes_are_tokens_shared_by_several_tables_not_table_words_numbers_or_qualifiers():
    toks = events.release_tokens(FILES)
    assert {"pilgrimage", "a1c5p1", "tkt"} <= toks
    assert not toks & {"enemy", "3", "hard", "normal", "re", "battle5", "mirrordungeon"}
    assert events.code("battle-story", "storybattle-pilgrimage-normal", toks) == "pilgrimage"
    assert events.code("dungeonMap", "dungeonMap-pilgrimage-hard", toks) == "pilgrimage"
    assert events.code("buff", "buff-enemy-a1c5p1", toks) == "a1c5p1" and events.code("dungeon", "dungeon-tkt-re", toks) == "tkt"
    assert events.code("ego", "ego-3", toks) is None and events.code("enemy", "enemy", toks) is None
    assert events.code("battle-mirrordungeon", "battle-mirrordungeon-mirrordungeon-battle5-0", toks) is None  # a shard


def test_events_are_named_from_their_stages_subchapters():
    stages = {"battle-story": [{"id": 912001}, {"id": 10602}]}
    src = {id(stages["battle-story"][0]): "pilgrimage", id(stages["battle-story"][1]): "a1c6p1"}
    chapters = {9120: ("event", "Pilgrimage of Compassion"), 106: ("story", "Canto VI")}
    names = events.names(stages, src, chapters, {912001: 9120, 10602: 106})
    assert names == {"pilgrimage": "Pilgrimage of Compassion", "a1c6p1": "Canto VI"}
    assert events.label("a1c6p1", names) == "Canto VI · part 1"
    assert events.label("walpu6", names) == "Walpurgis Night 6" and events.label("zzz", names) == "zzz"
