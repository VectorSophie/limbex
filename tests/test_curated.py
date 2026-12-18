from limbex import curated


def test_curated_labels_annotate_discovered_actions_and_report_stale_ones():
    entry = {"actions": {"S1": {"label": {"en": "Bastard sword"}, "source": "curated", "confidence": "confirmed"},
                         "S99": {"label": {"en": "Gone"}}},
             "params": {"variant": {"label": {"en": "Form"}, "scope": "global", "values": {"0": {"en": "Mask"}, "7": {"en": "?"}}}}}
    clips = [{"action": "S1", "variant": "0", "variants": ["0", "1"]}, {"action": "S1", "variant": "1", "variants": ["0", "1"]},
             {"action": "S2", "variant": None, "variants": []}]
    out = curated.annotate(clips, entry, game_labels={"S2": {"en": "Overbreathe"}})
    s1 = out["clips"][0]
    assert s1["label"] == {"en": "Bastard sword"} and s1["label_source"] == "curated" and s1["variant_label"] == {"en": "Mask"}
    assert out["clips"][1]["variant_label"] is None  # value 1 has no curated label: shown under its internal name
    assert out["clips"][2]["label"] == {"en": "Overbreathe"} and out["clips"][2]["label_source"] == "game"
    assert out["params"]["variant"]["scope"] == "global"
    assert sorted(out["stale"]) == ["action S99", "variant value 7"]


def test_shipped_curated_files_parse():
    assert curated.load("identity", "10115")["actions"]["S3"]["label"]["en"] == "Scythe"
    assert curated.load("identity", "99999") == {}


def test_each_parameter_gets_its_curated_label_and_value_labels():
    entry = {"params": {"variant": {"label": {"en": "Bullet"}, "values": {"b0": {"en": "Bullet 1"}}}}}
    ps = [{"name": "set", "values": ["b0", "b1"]}, {"name": "promotion", "values": ["promotion_Before", "promotion_After"]}]
    out = curated.annotate([{"action": "Corrosion", "variant": "b0 · promotion_Before", "choice": ["b0", "promotion_Before"], "params": ps}], entry)
    p = out["clips"][0]["params"]
    assert p[0]["label"] == {"en": "Bullet"} and p[0]["labels"] == {"b0": {"en": "Bullet 1"}}
    assert "label" not in p[1] and p[1]["labels"] == {}  # unlabelled: internal names
    assert out["stale"] == []


def test_kind_defaults_apply_under_entity_labels_and_are_never_stale(tmp_path, monkeypatch):
    import json
    (tmp_path / "ego").mkdir()
    (tmp_path / "ego" / "_default.json").write_text(json.dumps({"params": {"promotion": {"label": {"en": "Threadspin"},
                                                                 "values": {"promotion_Before": {"en": "Below III"}, "promotion_After": {"en": "III+"}}}}}))
    (tmp_path / "ego" / "1.json").write_text(json.dumps({"params": {"variant": {"values": {"b0": {"en": "Bullet 1"}}}}}))
    monkeypatch.setattr(curated, "HERE", tmp_path)
    e = curated.load("ego", "1")
    assert set(e["params"]) == {"promotion", "variant"} and curated.load("ego", "2")["params"]["promotion"]["label"] == {"en": "Threadspin"}
    out = curated.annotate([{"action": "A", "choice": ["b0"], "params": [{"name": "set", "values": ["b0"]}]}], e)
    assert out["stale"] == []  # the defaults' promotion values aren't in this entity: not stale


def test_ego_abnormality_links_ship_and_parse():
    links = curated.load_links("ego_abnormality")
    assert len(links) > 100 and "about" not in links and all("abnormality" in v for v in links.values())
