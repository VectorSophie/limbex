import json

from limbex import lines


def _loc(root, lang, sub, name, rows):
    d = root / lang / sub if sub else root / lang
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(json.dumps({"dataList": rows}, ensure_ascii=False), encoding="utf-8")


def test_subtitles_join_voice_text_by_clip_name_and_keep_their_group(tmp_path):
    for lang, t in (("en", "Father's strength…"), ("kr", "어버이께서는…")):
        _loc(tmp_path, lang, "PersonalityVoiceDlg", f"{lang.upper()}_Voice_DonQuixote_Bloodfiend_10310.json",
             [{"id": "smalltalk_10310_1", "dlg": t, "desc": "Chatter #1"}])
    _loc(tmp_path, "en", "BattleAnnouncerDlg", "EN_Announcer_Angela_12.json", [{"id": "announcer_cheer_12_1", "dlg": "I am the best…"}])
    _loc(tmp_path, "en", "", "EN_BattleSpeechBubbleDlg-a1c9p3.json", [{"id": "9SV-BAT1-BR3-3", "dlg": "Breaking through."}])
    s = lines.subtitles(tmp_path)
    assert s["smalltalk_10310_1"]["text"] == {"en": "Father's strength…", "kr": "어버이께서는…"}
    assert s["smalltalk_10310_1"]["label"]["en"] == "Chatter #1" and s["smalltalk_10310_1"]["group"].endswith("_10310")
    assert s["announcer_cheer_12_1"]["group"].endswith("_Angela_12") and s["9SV-BAT1-BR3-3"]["text"]["en"] == "Breaking through."
    assert lines.text_for(s, "battle_s1_10310_1-02") is None and lines.text_for(s, "smalltalk_10310_1-02")["en"].startswith("Father")


def test_bank_listing_reads_names_indexes_and_durations():
    out = "\n".join(json.dumps({"sampleRate": 48000, "numberOfSamples": n, "streamInfo": {"index": i, "name": nm, "total": 2}})
                    for i, (nm, n) in enumerate((("SFX_Whip_Hit_1", 57269), ("smalltalk_10310_1", 968160)), 1))
    rows = lines.parse_listing(out)
    assert rows == [{"index": 1, "name": "SFX_Whip_Hit_1", "duration": 1.19}, {"index": 2, "name": "smalltalk_10310_1", "duration": 20.17}]


def test_subtitles_drop_the_games_rich_text_tags(tmp_path):
    _loc(tmp_path, "en", "StoryData", "EN_S1003B.json", [{"id": 1, "model": "단테", "content": "<color=#293b95>Memory sloshes…</color>"}])
    _loc(tmp_path, "en", "PersonalityVoiceDlg", "EN_Voice_X_1.json", [{"id": "a_1", "dlg": "<b>Hey</b> you"}])
    assert lines.story_text(tmp_path, "S1003B")[1]["text"]["en"] == "Memory sloshes…"
    assert lines.subtitles(tmp_path)["a_1"]["text"]["en"] == "Hey you"
