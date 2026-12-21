from limbex import dialogue

STATIC = {
    "storytheater-main": [{"chapterId": 1, "subChapterId": 106, "storyList": [
        {"id": 2, "storyId": "S602B", "nodeId": 10602, "stageDetail": "Before"},
        {"id": 4, "storyId": "S603A", "nodeId": 10603, "stageDetail": "After"},
        {"id": 5, "nodeId": 11004, "rpgDetailInfo": {"storyTitle": "A"}}]}],  # an RPG entry without a story id
    "storytheater-other": [],
    "storytheater-personality": [{"characterId": 2, "storyList": [{"personalityId": 10202, "personalityStoryList": [{"storyId": "P10202", "order": 2}]}]}],
    "battle-story": [{"id": 912001, "story": {"enter": ["PC01A"]}}, {"id": 912003, "story": {"enter": [{"phase": 1, "storyID": "PC03X"}]}}],
}
CHAPTERS = {106: ("story", "Canto VI"), 9120: ("event", "Pilgrimage of Compassion")}
STAGE_SUB = {912001: 9120, 912003: 9120}


def test_every_story_with_dialogue_is_placed_or_marked_unplaced_never_dropped():
    """Discovery follows the dialogue files, not art or audio: theater stories keep chapter and order, identity stories
    their identity, stage-only stories (a retired event) their stage's subchapter, unreferenced ones inherit their id
    family's place as inferred, and the rest stay listed as unplaced."""
    ids = ["S602B", "S603A", "P10202", "PC01A", "PC02B", "PC03X", "1D306I"]
    out = {d["story"]: d for d in dialogue.place(ids, STATIC, CHAPTERS, STAGE_SUB, {10202: {"en": "W Corp. Faust"}})}
    assert set(out) == set(ids)
    assert out["S602B"]["episode"] == "Canto VI" and out["S602B"]["order"] < out["S603A"]["order"] and out["S603A"]["detail"] == "After"
    assert out["S602B"]["basis"] == "theater" and out["S602B"]["node"] == 10602
    assert out["P10202"]["group"] == "identity" and out["P10202"]["episode"] == "W Corp. Faust"
    assert out["PC01A"]["episode"] == "Pilgrimage of Compassion" and out["PC01A"]["basis"] == "stage"
    assert out["PC03X"]["basis"] == "stage"  # a {"storyID": ...} reference counts too
    assert out["PC02B"]["episode"] == "Pilgrimage of Compassion" and out["PC02B"]["basis"] == "family"
    assert out["1D306I"]["group"] == "unplaced" and out["1D306I"]["basis"] is None


def test_family_is_the_id_without_its_node_number():
    assert dialogue.family("S602B") == "S6" and dialogue.family("S1000B") == "S10" and dialogue.family("PC14I") == "PC"
    assert dialogue.family("E615I2") == "E6" and dialogue.family("1D306I") == "1D3"
