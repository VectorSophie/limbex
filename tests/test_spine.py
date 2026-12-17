import json
import os
import shutil

import pytest

from limbex import spine

NODEFAULT = {"skeleton": {"spine": "4.0.64"}, "bones": [{"name": "root"}], "slots": [{"name": "s", "bone": "root"}],
             "skins": [{"name": "normal", "attachments": {"s": {"m": {"type": "mesh", "uvs": [0, 0, 1, 0, 1, 1], "triangles": [0, 1, 2],
                                                                      "vertices": [0, 0, 1, 0, 1, 1], "hull": 3}}}},
                       {"name": "destroy", "attachments": {"s": {"l": {"type": "linkedmesh", "skin": "normal", "parent": "m"}}}}],
             "animations": {}}


def test_missing_default_skin_becomes_a_non_empty_first_skin():
    # spine-cpp 4.2 drops an EMPTY default skin while the converter counts it: every later skin index shifts by one
    d = spine.prepare(json.loads(json.dumps(NODEFAULT)))
    assert d["skins"][0]["name"] == "default" and d["skins"][0]["attachments"]
    (att,) = [a for s in d["skins"][0]["attachments"].values() for a in s.values()]
    assert att["type"] == "point"
    assert [s["name"] for s in d["skins"][1:]] == ["normal", "destroy"]


def test_default_skin_not_first_is_moved_first():
    d = json.loads(json.dumps(NODEFAULT))
    d["skins"].append({"name": "default", "attachments": {"s": {"r": {}}}})
    assert [s["name"] for s in spine.prepare(d)["skins"]] == ["default", "normal", "destroy"]


def test_skins_as_dict_or_missing():
    assert spine.prepare({"skins": {"default": {"s": {"r": {}}}}})["skins"] == [{"name": "default", "attachments": {"s": {"r": {}}}}]
    assert spine.prepare({"slots": [{"name": "s", "bone": "root"}]})["skins"][0]["name"] == "default"


def test_negative_scale_mix_of_absolute_transform_constraints_is_clamped():
    # 4.0 ignores negative scale mixes on world (non-local, non-relative) constraints; 4.2 applies them
    d = {"transform": [{"name": "w", "mixScaleX": -0.5}, {"name": "l", "local": True, "mixScaleX": -0.5}],
         "animations": {"a": {"transform": {"w": [{"time": 0, "mixScaleX": -1, "mixScaleY": 0.5}, {"time": 1}],
                                            "l": [{"time": 0, "mixScaleX": -1}]}}}}
    d = spine.prepare(d)
    assert d["transform"][0]["mixScaleX"] == 0 and d["transform"][0]["mixScaleY"] == 0  # Y defaults to X before clamping
    assert d["transform"][1]["mixScaleX"] == -0.5
    k = d["animations"]["a"]["transform"]["w"]
    assert (k[0]["mixScaleX"], k[0]["mixScaleY"]) == (0, 0.5)
    assert d["animations"]["a"]["transform"]["l"][0]["mixScaleX"] == -1


@pytest.mark.skipif(not spine.find_converter(), reason="needs the converter")
def test_convert_tree_handles_non_ascii_folders(tmp_path):
    sp = tmp_path / "한글 경로" / "spine"; sp.mkdir(parents=True)
    (sp / "x.json").write_text(json.dumps(NODEFAULT), encoding="utf-8")
    ok, fixed, bad = spine.convert_tree(spine.find_converter(), str(tmp_path))
    assert (ok, bad) == (1, 0) and (sp / "x.skel").stat().st_size > 0


def test_converter_runs_with_the_runtime_on_path_and_no_stdin(tmp_path, monkeypatch):
    import subprocess
    seen = {}

    def run(argv, **kw):
        seen.update(kw)
        open(argv[2], "wb").write(b"x")
        return subprocess.CompletedProcess(argv, 0)
    monkeypatch.setattr(spine.subprocess, "run", run)
    assert spine._run(["conv"], tmp_path / "a.json", tmp_path / "a.skel")
    assert seen["stdin"] is subprocess.DEVNULL and seen["timeout"]
    assert seen["env"]["PATH"].split(os.pathsep)[0] == os.path.dirname(spine.sys.executable)


HANAFUDA = {"skeleton": {"spine": "4.0.64"}, "bones": [{"name": "root"}],
            "slots": [{"name": s, "bone": "root"} for s in ("back_hair", "belt1", "eye")],
            "skins": [{"name": "default", "attachments": {"back_hair": {"back_hair": {}}, "belt1": {"belt1": {"type": "mesh"}}}},
                      {"name": "angry", "attachments": {"eye": {"e": {"type": "linkedmesh", "path": "eye_angry", "parent": "x"}},
                                                        "belt1": {"bb": {"type": "boundingbox"}}}}],
            "animations": {}}


def _spine_dir(tmp_path, atlas, pages=("x.png",)):
    sp = tmp_path / "Ishmael" / "spine"; sp.mkdir(parents=True)
    (sp / "x.json").write_text(json.dumps(HANAFUDA), encoding="utf-8")
    if atlas is not None:
        (sp / "x.atlas").write_text(atlas, encoding="utf-8")
    for p in pages:
        (sp / p).write_bytes(b"png")
    return tmp_path


def test_check_lists_every_region_its_atlas_lacks_in_every_skin(tmp_path):
    # the Hanafuda report: the illustration skeleton opened with the SD atlas, which names its hair "backhair"
    root = _spine_dir(tmp_path, "x.png\nsize:4,4\nbackhair\nbounds:0,0,1,1\neye_angry\nbounds:0,0,1,1\n")
    (p,) = spine.check(str(root))
    assert p["skeleton"] == os.path.join("Ishmael", "spine", "x.json") and p["missing"] == ["back_hair", "belt1"]


def test_check_accepts_a_complete_pair_and_flags_missing_atlas_or_pages(tmp_path):
    ok = "x.png\nsize:4,4\nback_hair\nbounds:0,0,1,1\nbelt1\nbounds:0,0,1,1\neye_angry\nbounds:0,0,1,1\n"
    assert spine.check(str(_spine_dir(tmp_path / "a", ok))) == []
    (p,) = spine.check(str(_spine_dir(tmp_path / "b", ok, pages=())))
    assert p["missing_pages"] == ["x.png"]
    (p,) = spine.check(str(_spine_dir(tmp_path / "c", None)))
    assert p["no_atlas"]
