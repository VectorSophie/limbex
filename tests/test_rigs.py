from pathlib import Path
import json
import os

import pytest

from limbex import rigs


def skel(bones, slots, skins, anims=None, version="4.0.64", **extra):
    return dict(skeleton={"spine": version, "x": 0, "y": 0, "width": 10, "height": 10}, bones=bones, slots=slots,
                skins=skins, animations=anims or {}, **extra)


def atlas(page, regions):
    return page + "\nsize:64,64\nfilter:Linear,Linear\n" + "".join(f"{r}\nbounds:0,0,8,8\n" for r in regions)


ROOT = {"name": "root"}
HAIR = {"name": "hair", "parent": "root", "y": 5}
WAVE = {"bones": {"hair": {"rotate": [{"time": 0}, {"time": 1, "value": 20}]}}}

BACK = skel([ROOT, HAIR], [{"name": "22", "bone": "hair", "attachment": "22"}],
            [{"name": "default", "attachments": {"22": {"22": {"type": "mesh", "uvs": [0, 0, 1, 0, 1, 1],
              "triangles": [0, 1, 2], "hull": 3,
              "vertices": [1, 1, 1, 0, 1, 1, 1, 2, 1, 1, 1, 1, 0, 1, 1]}}}}],
            {"idle": WAVE})
BODY = skel([ROOT, HAIR, {"name": "arm", "parent": "root", "x": 3}],
            [{"name": "0", "bone": "arm", "attachment": "0"}, {"name": "22b", "bone": "root"}],
            [{"name": "default", "attachments": {"0": {"0": {"width": 8, "height": 8}}}}],
            {"idle": WAVE, "point": {"bones": {"arm": {"rotate": [{"time": 0, "value": 5}]}}}})


def layers(*pairs):
    return [rigs.Layer(name, json.loads(json.dumps(d)), a) for name, d, a in pairs]


def test_identical_bones_are_shared_and_back_layer_draws_first():
    d, a = rigs.combine(layers(("Ahab_ism_backhair", BACK, atlas("hair.png", ["22"])),
                               ("Ahab_ism", BODY, atlas("body.png", ["0"]))))
    assert [b["name"] for b in d["bones"]] == ["root", "hair", "arm"]
    assert [s["name"] for s in d["slots"]] == ["22", "0", "22b"]
    assert set(d["animations"]) == {"idle", "point"}
    assert list(d["animations"]["idle"]["bones"]) == ["hair"]  # one timeline, not two
    assert "hair.png" in a and "body.png" in a


def test_weighted_mesh_bone_indices_follow_the_merged_bone_list():
    # back layer's bones are [root, hair]; put it in front so its bones are appended after the body's: indices change
    front = json.loads(json.dumps(BACK))
    front["bones"][1] = {"name": "hair", "parent": "root", "y": 99}  # conflicts with the body's hair
    d, _ = rigs.combine(layers(("body", BODY, atlas("b.png", ["0"])), ("hairfront", front, atlas("h.png", ["22"]))))
    names = [b["name"] for b in d["bones"]]
    assert names == ["root", "hair", "arm", "hair@hairfront"]
    v = d["skins"][0]["attachments"]["22"]["22"]["vertices"]
    # each vertex: count, then (bone index, x, y, weight); the index for "hair" must now point at hair@hairfront
    assert [v[1], v[6], v[11]] == [names.index("hair@hairfront")] * 3
    assert d["animations"]["idle"]["bones"].keys() == {"hair", "hair@hairfront"}


def test_conflicting_bone_renames_its_children_too():
    a = skel([ROOT, {"name": "b1", "parent": "root", "x": 1}, {"name": "b2", "parent": "b1"}], [], [])
    b = skel([ROOT, {"name": "b1", "parent": "root", "x": 2}, {"name": "b2", "parent": "b1"}], [], [])
    d, _ = rigs.combine(layers(("a", a, ""), ("b", b, "")))
    assert {x["name"]: x.get("parent") for x in d["bones"]} == {"root": None, "b1": "root", "b2": "b1",
                                                                  "b1@b": "root", "b2@b": "b1@b"}


def test_slot_and_region_collisions_are_renamed():
    one = skel([ROOT], [{"name": "0", "bone": "root", "attachment": "0"}], [{"name": "default", "attachments": {"0": {"0": {}}}}])
    d, a = rigs.combine(layers(("front", one, atlas("f.png", ["0"])), ("back", one, atlas("b.png", ["0"]))))
    assert [s["name"] for s in d["slots"]] == ["0", "0@back"]
    att = d["skins"][0]["attachments"]["0@back"]["0"]
    assert att["path"] == "back/0" and "\nback/0\n" in a


def test_shared_atlas_page_is_listed_once():
    one = skel([ROOT], [{"name": "s", "bone": "root", "attachment": "r"}], [{"name": "default", "attachments": {"s": {"r": {}}}}])
    d, a = rigs.combine(layers(("x", one, atlas("p.png", ["r"])), ("y", one, atlas("p.png", ["r"]))))
    assert a.count("p.png") == 1 and "path" not in d["skins"][0]["attachments"]["s@y"]["r"]


def test_draw_order_keys_of_two_layers_combine():
    a = skel([ROOT], [{"name": "a1", "bone": "root"}, {"name": "a2", "bone": "root"}], [],
             {"anim": {"drawOrder": [{"time": 0, "offsets": [{"slot": "a1", "offset": 1}]}]}})
    b = skel([ROOT], [{"name": "b1", "bone": "root"}, {"name": "b2", "bone": "root"}], [],
             {"anim": {"drawOrder": [{"time": 0.5, "offsets": [{"slot": "b1", "offset": 1}]}]}})
    d, _ = rigs.combine(layers(("a", a, ""), ("b", b, "")))
    keys = d["animations"]["anim"]["drawOrder"]
    # at 0.5 a's key (still in force) and b's key both apply: a later key must not reset the other layer's order
    assert keys == [{"time": 0, "offsets": [{"slot": "a1", "offset": 1}]},
                    {"time": 0.5, "offsets": [{"slot": "a1", "offset": 1}, {"slot": "b1", "offset": 1}]}]


def test_different_spine_versions_are_refused():
    with pytest.raises(rigs.Unsupported):
        rigs.combine(layers(("a", BACK, ""), ("b", skel([ROOT], [], [], version="3.8.99"), "")))


def _write(d, name, data, atlas_text, pages):
    (d / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    (d / f"{name}.atlas").write_text(atlas_text, encoding="utf-8")
    for p in pages:
        (d / p).write_bytes(b"png:" + p.encode())


def test_casefold_collisions_renamed_with_their_atlas_pages(tmp_path):
    from limbex import identities
    sp = tmp_path / "x" / "spine"; sp.mkdir(parents=True)
    (sp / "Case").write_text("")
    if (sp / "case").exists():  # Windows/macOS: such names can't coexist (unity.save numbers the second one instead)
        pytest.skip("case-insensitive file system")
    (sp / "Case").unlink()
    _write(sp, "Ahab_ism", BODY, atlas("Ahab_ism.png", ["0"]) + "\n" + atlas("Ahab_ism_2.png", ["1"]), ["Ahab_ism.png", "Ahab_ism_2.png"])
    _write(sp, "ahab_ism", BACK, atlas("ahab_ism.png", ["22"]), ["ahab_ism.png"])
    recs = [{"path": str(sp / "ahab_ism.json")}, {"path": str(sp / "ahab_ism.png")}]
    identities.casefold_unique(str(tmp_path), recs)
    names = sorted(p.name for p in sp.iterdir())
    assert len({n.casefold() for n in names}) == len(names)
    assert {"Ahab_ism.json", "Ahab_ism.atlas", "Ahab_ism.png", "Ahab_ism_2.png"} <= set(names)
    moved = next(n for n in names if n.endswith(".atlas") and n != "Ahab_ism.atlas")
    page = (sp / moved).read_text().split("\n")[0]
    assert (sp / page).read_bytes() == b"png:ahab_ism.png" and (sp / (moved[:-6] + ".json")).exists()
    assert all(os.path.exists(r["path"]) for r in recs)


def test_finish_combines_a_layered_rig_under_the_main_name(tmp_path):
    """The complete skeleton is the default (main layer's name); the game's separate layers are kept in layers/."""
    from limbex import identities
    sp = tmp_path / "spine"; sp.mkdir()
    _write(sp, "Ahab_ism_backhair", BACK, atlas("Ahab_ism_backhair.png", ["22"]), ["Ahab_ism_backhair.png"])
    _write(sp, "Ahab_ism", BODY, atlas("Ahab_ism.png", ["0"]), ["Ahab_ism.png"])
    _write(sp, "other", BODY, atlas("Ahab_ism.png", ["0"]), [])  # not in the rig, shares the body's page
    lay = lambda n: {"skeleton": str(sp / f"{n}.json"), "atlas": [str(sp / f"{n}.atlas")], "active": True}  # noqa: E731
    identities.write_rig({"name": "Ahab_ism", "prefab": "p", "parent": "Pivot", "same_space": True,
                          "layers": [lay("Ahab_ism_backhair"), lay("Ahab_ism")]})
    recs = [{"path": str(sp / "Ahab_ism_backhair.json"), "bundle": "b", "path_id": 7, "role": "owns"}]
    identities.combine_rigs(str(tmp_path), recs)
    d = json.loads((sp / "Ahab_ism.json").read_text(encoding="utf-8"))
    assert [s["name"] for s in d["slots"]] == ["22", "0", "22b"]  # hair behind the body
    pages = [b.split("\n")[0] for b in (sp / "Ahab_ism.atlas").read_text().strip().split("\n\n")]
    assert pages == ["Ahab_ism_2.png", "Ahab_ism_3.png"]  # Ahab_ism.png stays: "other" still uses it
    assert (sp / "Ahab_ism.png").read_bytes() == b"png:Ahab_ism.png"
    assert (sp / "Ahab_ism_2.png").read_bytes() == b"png:Ahab_ism_backhair.png"
    assert (sp / "Ahab_ism_3.png").read_bytes() == b"png:Ahab_ism.png"
    L = sp / "layers"
    assert {p.name for p in L.iterdir()} == {"Ahab_ism_backhair.json", "Ahab_ism_backhair.atlas", "Ahab_ism_backhair.png",
                                             "Ahab_ism.json", "Ahab_ism.atlas", "Ahab_ism.png"}
    assert json.loads((L / "Ahab_ism.json").read_text())["slots"] == BODY["slots"]  # the game's own layer, untouched
    assert not (sp / "Ahab_ism_backhair.json").exists() and (sp / "other.atlas").exists()
    rig = json.loads((sp / "Ahab_ism.rig.json").read_text(encoding="utf-8"))
    assert rig["combined"] == {"skeleton": "Ahab_ism.json", "atlas": "Ahab_ism.atlas", "animation": None}
    assert [l["skeleton"] for l in rig["layers"]] == ["layers/Ahab_ism_backhair.json", "layers/Ahab_ism.json"]
    assert recs[0]["path"] == str(L / "Ahab_ism_backhair.json")  # moved files keep their provenance record
    src = {Path(os.path.relpath(r["path"], sp)).as_posix(): r for r in recs}
    assert src["Ahab_ism.json"]["role"] == "derived"
    assert sorted(Path(os.path.relpath(x, sp)).as_posix() for x in src["Ahab_ism.json"]["sources"]) == sorted(
        f"layers/{n}" for n in ("Ahab_ism_backhair.json", "Ahab_ism_backhair.atlas", "Ahab_ism.json", "Ahab_ism.atlas"))


def test_finish_explains_a_rig_it_cannot_combine(tmp_path):
    from limbex import identities
    sp = tmp_path / "spine"; sp.mkdir()
    _write(sp, "a", BACK, atlas("a.png", ["22"]), ["a.png"])
    _write(sp, "b", BODY, atlas("b.png", ["0"]), ["b.png"])
    lay = lambda n: {"skeleton": str(sp / f"{n}.json"), "atlas": [str(sp / f"{n}.atlas")], "active": True}  # noqa: E731
    identities.write_rig({"name": "kids", "prefab": "p", "parent": "x", "same_space": False, "layers": [lay("a"), lay("b")]})
    identities.combine_rigs(str(tmp_path), [])
    rig = json.loads((sp / "kids.rig.json").read_text(encoding="utf-8"))
    assert rig["combined"] is None and "placed separately" in rig["why"]
    assert not (sp / "layers").exists() and (sp / "a.json").exists()


def test_atlas_page_names_may_contain_spaces(tmp_path):
    from limbex import identities
    sp = tmp_path / "spine"; sp.mkdir()
    (sp / "wcorp ryoshu.atlas").write_text(atlas("wcorp ryoshu.png", ["0"]), encoding="utf-8")
    (tmp_path / "textures").mkdir()
    (tmp_path / "textures" / "wcorp ryoshu.png").write_bytes(b"png")
    identities.atlas_pages(str(tmp_path), lambda n: None)
    assert (sp / "wcorp ryoshu.png").exists()


def test_duplicate_atlas_name_keeps_its_extension(tmp_path):
    from types import SimpleNamespace as NS
    from limbex import unity
    o = lambda pid: NS(type=NS(name="TextAsset"), path_id=pid, read=lambda: NS(m_Script="page.png\nsize:1,1\n"))  # noqa: E731
    a = unity.save(o(1), str(tmp_path / "spine" / "x.atlas"))
    b = unity.save(o(2), str(tmp_path / "spine" / "x.atlas"))
    assert os.path.basename(a) == "x.atlas" and os.path.basename(b) == "x_2.atlas"


def test_layers_starting_on_different_animations_get_a_start_animation(tmp_path):
    from limbex import identities
    sp = tmp_path / "spine"; sp.mkdir()
    front = json.loads(json.dumps(BODY)); front["animations"] = {"animation": front["animations"]["point"]}
    _write(sp, "back", BACK, atlas("back.png", ["22"]), ["back.png"])
    _write(sp, "front", front, atlas("front.png", ["0"]), ["front.png"])
    lay = lambda n, a: {"skeleton": f"{n}.json", "atlas": [f"{n}.atlas"], "active": True, "animation": a}  # noqa: E731
    (sp / "r.rig.json").write_text(json.dumps({"name": "r", "same_space": True, "layers": [lay("back", "idle"), lay("front", "animation")]}))
    identities.combine_rigs(str(tmp_path), [])
    d = json.loads((sp / "front.json").read_text(encoding="utf-8"))
    assert set(d["animations"]["start"]["bones"]) == {"hair", "arm"}
    assert json.loads((sp / "r.rig.json").read_text())["combined"]["animation"] == "start"


def test_same_layers_in_two_prefabs_are_one_rig():
    lay = lambda s: {"skeleton": s, "active": True}  # noqa: E731
    r = rigs.dedupe([{"name": "a", "prefab": "10208_gacksung", "layers": [lay("x.json"), lay("y.json")]},
                     {"name": "a", "prefab": "10208_Faust_SwordGroupAppearance", "layers": [lay("x.json"), lay("y.json")]},
                     {"name": "b", "prefab": "other", "layers": [lay("y.json"), lay("x.json")]}])
    assert [x["prefab"] for x in r] == ["10208_gacksung", "other"]
    assert r[0]["also_in"] == ["10208_Faust_SwordGroupAppearance"]


def test_finish_only_touches_its_own_identity_folder(tmp_path):
    from limbex import export
    from limbex.kinds import identity
    for ident in ("10201_Base", "10208_SwordGroup"):
        sp = tmp_path / ident / "spine"; sp.mkdir(parents=True)
        _write(sp, "a", BACK, atlas("a.png", ["22"]), ["a.png"])
        _write(sp, "b", BODY, atlas("b.png", ["0"]), ["b.png"])
        (sp / "r.rig.json").write_text(json.dumps({"name": "r", "same_space": True, "layers": [
            {"skeleton": f"{n}.json", "atlas": [f"{n}.atlas"], "active": True} for n in "ab"]}))
    mine = [{"path": str(tmp_path / "10201_Base" / "spine" / "a.json"), "bundle": "x", "path_id": 1, "role": "owns"}]
    new = identity.finish(None, None, tmp_path, export.Options(shared_deps=False, formats="original"), None, records=mine)
    assert (tmp_path / "10201_Base" / "spine" / "layers").exists()
    assert not (tmp_path / "10208_SwordGroup" / "spine" / "layers").exists()
    assert all("10208" not in r["path"] for r in new)


def test_finish_moves_the_workers_records_with_the_layers(tmp_path):
    from limbex import export
    from limbex.kinds import identity
    sp = tmp_path / "1_X" / "spine"; sp.mkdir(parents=True)
    _write(sp, "a", BACK, atlas("a.png", ["22"]), ["a.png"])
    _write(sp, "b", BODY, atlas("b.png", ["0"]), ["b.png"])
    (sp / "r.rig.json").write_text(json.dumps({"name": "r", "same_space": True, "layers": [
        {"skeleton": f"{n}.json", "atlas": [f"{n}.atlas"], "active": True} for n in "ab"]}))
    recs = [{"path": str(sp / f), "bundle": "x", "path_id": i, "role": "owns"} for i, f in enumerate(["a.json", "b.json", "b.png"])]
    new = identity.finish(None, None, tmp_path, export.Options(shared_deps=False, formats="original"), None, records=recs)
    assert [Path(os.path.relpath(r["path"], sp)).as_posix() for r in recs] == ["layers/a.json", "layers/b.json", "layers/b.png"]
    paths = [r["path"] for r in recs + new]
    assert len(paths) == len(set(paths))


def test_a_placed_layer_hangs_under_its_own_placement_bone():
    """A layer the game draws at another offset/scale keeps its own bones, under a bone holding that placement."""
    L = layers(("Ahab_ism_backhair", BACK, atlas("hair.png", ["22"])), ("Ahab_ism", BODY, atlas("body.png", ["0"])))
    L[0].place = (10.0, 0.0, 0.5, 0.5)
    d, _ = rigs.combine(L)
    by = {b["name"]: b for b in d["bones"]}
    assert d["bones"][0] == {"name": "limbex_root"}
    assert by["place@Ahab_ism_backhair"] == {"name": "place@Ahab_ism_backhair", "parent": "limbex_root", "x": 10.0, "y": 0.0,
                                             "scaleX": 0.5, "scaleY": 0.5}
    assert by["root@Ahab_ism_backhair"]["parent"] == "place@Ahab_ism_backhair"
    assert by["hair@Ahab_ism_backhair"]["parent"] == "root@Ahab_ism_backhair" and by["root"]["parent"] == "limbex_root"
    assert d["slots"][0]["bone"] == "hair@Ahab_ism_backhair"
    assert "hair@Ahab_ism_backhair" in d["animations"]["idle"]["bones"] and "hair" in d["animations"]["idle"]["bones"]


def test_a_placed_layer_must_inherit_its_placement_exactly():
    L = layers(("a", skel([ROOT, dict(HAIR, transform="noScale")], [], []), ""), ("b", BODY, ""))
    L[0].place = (1.0, 0.0, 2.0, 2.0)
    with pytest.raises(rigs.Unsupported, match="noScale"):
        rigs.combine(L)


def test_placements_from_the_prefab():
    lay = lambda sk, pos, sc, ds=0.002: {"skeleton": sk, "position": [*pos, 0], "scale": [*sc, 1], "data_scale": ds,  # noqa: E731
                                         "rotation": [0, 0, 0, 1], "anchored": [], "flip": [0, 0], "component": "SkeletonAnimation"}
    # Maggot Apple: apple and body, both flipped, the apple 0.35 units left
    p = rigs.placements([lay("apple.json", (-0.04, 0), (-1, 1)), lay("body.json", (-0.39, 0), (-1, 1))], base=1)
    assert p[1] is None and [round(v, 6) for v in p[0]] == [-175.0, 0.0, 1.0, 1.0]  # x flipped with the base
    p = rigs.placements([lay("guard.json", (1, 0), (1, 1), 0.004), lay("body.json", (0, 0), (1, 1))], base=1)
    assert [round(v, 6) for v in p[0]] == [500.0, 0.0, 2.0, 2.0]
    with pytest.raises(rigs.Unsupported, match="copies"):
        rigs.placements([lay("pin.json", (-1, 0), (1, 1)), lay("pin.json", (1, 0), (1, 1))], base=0)
    with pytest.raises(rigs.Unsupported, match="rotation"):
        rigs.placements([dict(lay("a.json", (0, 0), (1, 1)), rotation=[0, 0, 0.7, 0.7]), lay("b.json", (1, 0), (1, 1))], base=1)


def test_finish_combines_separately_placed_layers_with_placement_bones(tmp_path):
    from limbex import identities
    sp = tmp_path / "spine"; sp.mkdir()
    _write(sp, "a", BACK, atlas("a.png", ["22"]), ["a.png"])
    _write(sp, "b", BODY, atlas("b.png", ["0"]), ["b.png"])
    lay = lambda n, x: {"skeleton": str(sp / f"{n}.json"), "atlas": [str(sp / f"{n}.atlas")], "active": True,  # noqa: E731
                        "position": [x, 0, 0], "scale": [1, 1, 1], "data_scale": 0.01, "rotation": [0, 0, 0, 1],
                        "anchored": [], "flip": [0, 0], "component": "SkeletonAnimation", "animation": "idle"}
    identities.write_rig({"name": "liu", "prefab": "p", "parent": "x", "same_space": False, "layers": [lay("a", -0.015), lay("b", 0)]})
    identities.combine_rigs(str(tmp_path), [])
    rig = json.loads((sp / "liu.rig.json").read_text(encoding="utf-8"))
    assert rig["combined"], rig.get("why")
    d = json.loads((sp / rig["combined"]["skeleton"]).read_text(encoding="utf-8"))
    assert {b["name"]: b for b in d["bones"]}["place@a"]["x"] == -1.5


def test_layers_the_game_doesnt_draw_are_not_combined(tmp_path):
    """[SpineRenderer] rigs keep alternate skeletons with their renderers switched off (10202, 11202): those are
    states the game switches between, not layers drawn together."""
    from limbex import identities
    sp = tmp_path / "spine"; sp.mkdir()
    _write(sp, "a", BACK, atlas("a.png", ["22"]), ["a.png"])
    _write(sp, "b", BODY, atlas("b.png", ["0"]), ["b.png"])
    lay = lambda n, on: {"skeleton": str(sp / f"{n}.json"), "atlas": [str(sp / f"{n}.atlas")], "active": True, "enabled": on}  # noqa: E731
    identities.write_rig({"name": "alt", "prefab": "p", "parent": "x", "same_space": True, "layers": [lay("a", False), lay("b", True)]})
    identities.combine_rigs(str(tmp_path), [])
    rig = json.loads((sp / "alt.rig.json").read_text(encoding="utf-8"))
    assert rig["combined"] is None and "switches" in rig["why"]


def test_finish_reports_skeletons_their_atlas_cannot_dress(tmp_path):
    from limbex import export
    from limbex.kinds import identity
    sp = tmp_path / "10813_Hanafuda" / "spine"; sp.mkdir(parents=True)
    _write(sp, "a", BACK, atlas("a.png", ["nothing"]), ["a.png"])
    _write(sp, "b", BODY, atlas("b.png", ["0"]), ["b.png"])
    mine = [{"path": str(sp / "a.json"), "bundle": "x", "path_id": 1, "role": "owns"}]
    new = identity.finish(None, None, tmp_path, export.Options(shared_deps=False, formats="original"), None, records=mine)
    (p,) = [r["problem"] for r in new if "problem" in r]
    assert p["skeleton"].endswith(os.path.join("spine", "a.json")) and p["missing"]


class _SF:
    def __init__(self):
        self.objects, self.externals = {}, []


class _O:
    def __init__(self, sf, pid, tname, tree=None):
        import types
        self.assets_file, self.path_id, self.type, self._t = sf, pid, types.SimpleNamespace(name=tname), tree or {}
        sf.objects[pid] = self

    def read_typetree(self):
        return self._t


def _sda(sf, pid, skel_pid, atlas_pid):
    _O(sf, pid + 1, "MonoBehaviour", {"atlasFile": {"m_FileID": 0, "m_PathID": atlas_pid}})
    return _O(sf, pid, "MonoBehaviour", {"skeletonJSON": {"m_FileID": 0, "m_PathID": skel_pid},
                                         "atlasAssets": [{"m_FileID": 0, "m_PathID": pid + 1}]})


def test_skeletons_take_the_name_of_the_atlas_the_game_pairs_them_with(tmp_path):
    from limbex import identities
    sf, sp = _SF(), tmp_path / "spine"; sp.mkdir()
    for pid, f in ((2, "skeleton.json"), (4, "04_seven_ryoshu.atlas"), (6, "idle.json"), (7, "chick.atlas"), (8, "chick.json")):
        _O(sf, pid, "TextAsset"); (sp / f).write_text("{}")
    _sda(sf, 10, 2, 4); _sda(sf, 20, 6, 7); _sda(sf, 30, 8, 7)  # chick.atlas dresses two skeletons
    paths = {(id(sf), pid): str(sp / f) for pid, f in ((2, "skeleton.json"), (4, "04_seven_ryoshu.atlas"), (6, "idle.json"), (7, "chick.atlas"), (8, "chick.json"))}
    records = [{"path": p, "bundle": "b", "path_id": k[1], "role": "owns"} for k, p in paths.items()]
    identities.pair_atlases(list(sf.objects.values()), paths, records)
    assert sorted(os.listdir(sp)) == ["04_seven_ryoshu.atlas", "04_seven_ryoshu.json", "chick.atlas", "chick.json", "idle.atlas", "idle.json"]
    assert paths[(id(sf), 2)] == str(sp / "04_seven_ryoshu.json")
    assert {r["path"] for r in records} == {str(sp / f) for f in os.listdir(sp)}
    assert next(r for r in records if r["path"].endswith("idle.atlas"))["path_id"] == 7  # the copy keeps its source


def test_text_assets_are_typed_by_content_when_their_name_has_no_extension(tmp_path):
    """10516: the game names the atlas "blacksa_meursault_idle_atlas" and the skeleton "blacksa_meursault_idle.json"."""
    from types import SimpleNamespace as NS
    from limbex import unity
    o = lambda pid, text: NS(type=NS(name="TextAsset"), path_id=pid, read=lambda: NS(m_Script=text))  # noqa: E731
    a = unity.save(o(1, "\r\nb_idle.png\r\nsize:1971,1761\r\n"), str(tmp_path / "spine" / "b_idle_atlas"))
    j = unity.save(o(2, '{"skeleton": {}}'), str(tmp_path / "spine" / "b_idle.json"))
    assert os.path.basename(a) == "b_idle_atlas.atlas" and os.path.basename(j) == "b_idle.json"


def test_each_moved_layer_keeps_an_atlas_of_its_own_name(tmp_path):
    """10506: two skeletons named Rcorp_meur; the layer saved as Rcorp_meur_<id>.json is dressed by Rcorp_meur.atlas."""
    from limbex import identities, spine
    sp = tmp_path / "spine"; sp.mkdir()
    _write(sp, "a_77", BACK, atlas("a.png", ["22"]), ["a.png"])
    (sp / "a_77.atlas").rename(sp / "a.atlas")
    _write(sp, "b", BODY, atlas("b.png", ["0"]), ["b.png"])
    identities.write_rig({"name": "r", "prefab": "p", "parent": "x", "same_space": True, "layers": [
        {"skeleton": str(sp / "a_77.json"), "atlas": [str(sp / "a.atlas")], "active": True},
        {"skeleton": str(sp / "b.json"), "atlas": [str(sp / "b.atlas")], "active": True}]})
    identities.combine_rigs(str(tmp_path), [])
    assert (sp / "layers" / "a_77.atlas").exists() and spine.check(str(tmp_path)) == []


def test_skeletons_are_filed_by_the_renderer_that_draws_them(tmp_path):
    """10813: hanafuda_ishmael is drawn by a SkeletonGraphic in 10813_gacksung (the uptie illustration),
    hanafuda_ishmael_idle by a SkeletonAnimation in the battle prefab. Each moves with its atlas and pages."""
    from limbex import identities
    sf, sp = _SF(), tmp_path / "spine"; sp.mkdir()
    for n, pid in (("art", 2), ("art_idle", 4), ("orphan", 6)):
        _O(sf, pid, "TextAsset"); (sp / f"{n}.json").write_text("{}")
        (sp / f"{n}.atlas").write_text(f"{n}.png\nsize:1,1\nr\nbounds:0,0,1,1\n"); (sp / f"{n}.png").write_bytes(b"p")
    _O(sf, 10, "MonoBehaviour", {"skeletonJSON": {"m_FileID": 0, "m_PathID": 2}})
    _O(sf, 11, "MonoBehaviour", {"skeletonJSON": {"m_FileID": 0, "m_PathID": 4}})
    _O(sf, 20, "MonoBehaviour", {"skeletonDataAsset": {"m_FileID": 0, "m_PathID": 10}, "startingAnimation": "animation"})
    _O(sf, 21, "MonoBehaviour", {"skeletonDataAsset": {"m_FileID": 0, "m_PathID": 11}, "_animationName": "animation"})
    paths = {(id(sf), 2): str(sp / "art.json"), (id(sf), 4): str(sp / "art_idle.json"), (id(sf), 6): str(sp / "orphan.json"),
             (id(sf), 3): str(sp / "art.atlas")}  # rigs.find reads atlases through paths too
    records = [{"path": str(p)} for p in sp.iterdir()]
    identities.sort_spine(list(sf.objects.values()), paths, records)
    assert sorted(os.listdir(sp / "illustration")) == ["art.atlas", "art.json", "art.png"]
    assert sorted(os.listdir(sp / "sd")) == ["art_idle.atlas", "art_idle.json", "art_idle.png"]
    assert {"orphan.json", "orphan.atlas", "orphan.png"} <= set(os.listdir(sp))
    assert paths[(id(sf), 2)] == str(sp / "illustration" / "art.json") and paths[(id(sf), 3)] == str(sp / "illustration" / "art.atlas")
    assert {r["path"] for r in records} == {str(p) for p in sp.rglob("*") if p.is_file()}


def test_a_spine_class_the_user_did_not_pick_is_not_exported(tmp_path):
    from limbex import identities
    sf, sp = _SF(), tmp_path / "spine"; sp.mkdir()
    for n, pid in (("art", 2), ("art_idle", 4)):
        _O(sf, pid, "TextAsset"); (sp / f"{n}.json").write_text("{}")
        (sp / f"{n}.atlas").write_text(f"{n}.png\nsize:1,1\n"); (sp / f"{n}.png").write_bytes(b"p")
    _O(sf, 10, "MonoBehaviour", {"skeletonJSON": {"m_FileID": 0, "m_PathID": 2}})
    _O(sf, 11, "MonoBehaviour", {"skeletonJSON": {"m_FileID": 0, "m_PathID": 4}})
    _O(sf, 20, "MonoBehaviour", {"skeletonDataAsset": {"m_FileID": 0, "m_PathID": 10}, "startingAnimation": "a"})
    _O(sf, 21, "MonoBehaviour", {"skeletonDataAsset": {"m_FileID": 0, "m_PathID": 11}})
    paths = {(id(sf), 2): str(sp / "art.json"), (id(sf), 4): str(sp / "art_idle.json")}
    records = [{"path": str(p)} for p in sp.iterdir()]
    identities.sort_spine(list(sf.objects.values()), paths, records, keep=("sd",))
    assert not (sp / "illustration").exists() and sorted(os.listdir(sp / "sd")) == ["art_idle.atlas", "art_idle.json", "art_idle.png"]
    assert (id(sf), 2) not in paths and {r["path"] for r in records} == {str(p) for p in sp.rglob("*") if p.is_file()}
