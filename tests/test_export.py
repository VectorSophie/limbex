import json
import os
import tarfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

import pytest

from limbex import catalog, export, index, kinds
from limbex.backend import scheduler
from limbex.kinds import Entity, Facet, Job


def _tree(root, files):
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def test_collision_rename(tmp_path):
    out = tmp_path / "out"; _tree(out, {"Ishmael/a.png": b"old"})
    st = tmp_path / "st"; _tree(st, {"Ishmael/a.png": b"new", "Ishmael/b.png": b"b"})
    assert export.place(st, out, "rename") == {"written": 2, "skipped": 0}
    assert (out / "Ishmael/a.png").read_bytes() == b"old" and (out / "Ishmael/a (2).png").read_bytes() == b"new"


def test_collision_skip_and_overwrite(tmp_path):
    out = tmp_path / "out"; _tree(out, {"a.png": b"old"})
    st = tmp_path / "st"; _tree(st, {"a.png": b"new"})
    assert export.place(st, out, "skip") == {"written": 0, "skipped": 1} and (out / "a.png").read_bytes() == b"old"
    _tree(st, {"a.png": b"new"})
    export.place(st, out, "overwrite")
    assert (out / "a.png").read_bytes() == b"new"


def test_targz_and_zip_contain_same_paths(tmp_path):
    st = tmp_path / "st"; _tree(st, {"Ishmael/10813/poses/x.png": b"x", "Ishmael/10813/spine/y.atlas": b"y"})
    z = export.package(st, tmp_path / "out", "zip", "limbex-export", "rename")
    t = export.package(st, tmp_path / "out", "targz", "limbex-export", "rename")
    assert z.endswith(".zip") and t.endswith(".tar.gz")
    assert sorted(zipfile.ZipFile(z).namelist()) == sorted(m.name for m in tarfile.open(t).getmembers() if m.isfile())


def test_archive_name_collision(tmp_path):
    st = tmp_path / "st"; _tree(st, {"a.png": b"x"})
    a = export.package(st, tmp_path / "out", "zip", "e", "rename")
    b = export.package(st, tmp_path / "out", "zip", "e", "rename")
    assert a != b and os.path.basename(b) == "e (2).zip"


def test_korean_output_dir(tmp_path):
    st = tmp_path / "st"; _tree(st, {"이스마엘/a.png": b"x"})
    out = tmp_path / "내보내기"
    export.place(st, out, "rename")
    assert (out / "이스마엘/a.png").exists()
    _tree(st, {"이스마엘/a.png": b"x"})
    z = export.package(st, out, "zip", "묶음", "rename")
    assert zipfile.ZipFile(z).namelist() == ["이스마엘/a.png"]


def test_sinner_folder_is_ascii():
    assert export.ascii_name("Ryōshū") == "Ryoshu" and export.ascii_name("Don Quixote") == "DonQuixote"


# ── a fake kind, so export.run can be tested without game data
def fake_unit(name, out, delay=0.0):
    time.sleep(delay)
    p = os.path.join(out, f"{name}.png")
    os.makedirs(out, exist_ok=True)
    open(p, "wb").write(b"x")
    return {"files": [{"path": p, "bundle": name, "path_id": 1, "role": "owns"}], "counts": {"poses": 1}}


class FakeKind:
    KIND, NAME, FACETS, CONTENTS = "fake", {"en": "Fake"}, (), (("poses", {"en": "Poses"}, True),)

    @staticmethod
    def plan(db, e, options):
        return [Job(e.key, e.data["bundle"], 1, "test_export:fake_unit",
                    {"name": e.key, "out": None, "delay": e.data.get("delay", 0)})]

    @staticmethod
    def folder(e, options):
        return f"Fake/{e.key}"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setitem(kinds.REGISTRY, "fake", FakeKind)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    bundles = []
    for k in ("a", "b", "c"):
        b = tmp_path / "cache" / k / "v" / "__data"
        b.parent.mkdir(parents=True); b.write_bytes(b"x")
        bundles.append(str(b))
    monkeypatch.setattr(index, "_scan", lambda p: ([(p, 1, "Sprite", "s", "")], [], []))
    cat.scan(tmp_path / "cache", None, procs=1)
    cat.put_entities("fake", [(Entity("fake", k, {"en": k}, (i,), {"bundle": b, "delay": 0.3 if k != "a" else 0}), [Facet("x", "1", {})])
                              for i, (k, b) in enumerate(zip("abc", bundles))])
    return cat, bundles


def _sched():
    return scheduler.Scheduler(1, 8000, {}, executor=lambda n: ThreadPoolExecutor(n))


SEL = [{"kind": "fake", "key": k} for k in "abc"]


def test_run_writes_manifest(fake, tmp_path):
    cat, _ = fake
    r = export.run(cat, SEL, export.Options(), tmp_path / "out", _sched(), None, lambda: False, "j1")
    assert r["written"] == 3 and not r["failed"]
    m = (tmp_path / "out" / "limbex-manifest.json")
    assert m.exists() and '"role": "owns"' in m.read_text(encoding="utf-8") and '"Fake/a/a.png"' in m.read_text(encoding="utf-8")


def test_cancel_leaves_no_partial(fake, tmp_path):
    cat, _ = fake
    t = time.time()
    with pytest.raises(export.Cancelled):
        export.run(cat, SEL, export.Options(), tmp_path / "out", _sched(), None, lambda: time.time() - t > 0.1, "j2")
    assert not [p for p in (tmp_path / "out").iterdir() if p.name.startswith(".limbex-partial")]


def test_stale_bundle(fake, tmp_path):
    cat, bundles = fake
    with open(bundles[1], "ab") as f:
        f.write(b"game updated")
    r = export.run(cat, SEL, export.Options(), tmp_path / "out", _sched(), None, lambda: False, "j3")
    assert [f["key"] for f in r["failed"]] == ["b"] and r["failed"][0]["code"] == "stale_bundle"
    assert r["written"] == 2


def test_nothing_to_export_is_reported(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(FakeKind, "plan", staticmethod(lambda db, e, o: [] if e.key == "b" else
                                                       [Job(e.key, e.data["bundle"], 1, "test_export:fake_unit", {"name": e.key, "out": None})]))
    r = export.run(fake[0], SEL, export.Options(), tmp_path / "out", _sched(), None, lambda: False, "j4")
    assert [(f["key"], f["code"]) for f in r["failed"]] == [("b", "nothing_to_export")]


def test_cancel_during_planning_is_prompt(fake, tmp_path, monkeypatch):
    seen = []
    def slow_plan(db, e, o):
        time.sleep(0.3); seen.append(e.key)
        return [Job(e.key, e.data["bundle"], 1, "test_export:fake_unit", {"name": e.key, "out": None})]
    monkeypatch.setattr(FakeKind, "plan", staticmethod(slow_plan))
    stages = []
    t = time.time()
    with pytest.raises(export.Cancelled):
        export.run(fake[0], SEL, export.Options(), tmp_path / "out", _sched(), lambda s, d, n: stages.append(s),
                   lambda: time.time() - t > 0.4, "j5")
    assert len(seen) < 3 and stages[0] == "plan" and "export" not in stages


def test_export_stage_announced_before_first_unit(fake, tmp_path):
    stages = []
    export.run(fake[0], SEL, export.Options(), tmp_path / "out", _sched(), lambda s, d, n: stages.append((s, d)), lambda: False, "j6")
    assert ("export", 0) in stages


def test_asset_failures_reach_the_result_and_manifest(tmp_path, monkeypatch):
    """A unit that exported most files but lost some reports each lost asset, instead of a bare count."""
    import json
    from limbex import export
    from limbex.backend.scheduler import Result

    class Kind:
        CONTENTS = ()
        def plan(self, cat, e, o):
            from limbex.kinds import Job
            return [Job("b", "b", 1, "x:y", {"out": None})]
        def folder(self, e, o):
            return "unit"
    k = Kind()
    monkeypatch.setattr(export.kinds, "get", lambda kind: k)
    monkeypatch.setattr(export.kinds, "load", lambda cat, kind, key: object())
    monkeypatch.setattr(export, "_stale", lambda cat, b: False)
    lost = {"path_id": 7, "name": "skill1_3", "type": "Sprite", "error": "ValueError: bad"}

    class Sched:
        def run(self, jobs, progress, cancelled, **kw):
            (tmp_path / "staging-out").mkdir(exist_ok=True)
            return [Result(jobs[0], True, {"files": [], "counts": {"poses": 3, "failed": 1, "failures": [lost]}}, None, 1)]
    r = export.run(None, [{"kind": "identity", "key": "1"}], export.Options(), tmp_path / "out", Sched(), None, lambda: False, "t")
    assert any(f.get("code") == "asset_failed" and f.get("asset") == lost for f in r["failed"]), r["failed"]
    man = json.loads((tmp_path / "out" / "limbex-manifest.json").read_text(encoding="utf-8"))
    assert any(f.get("asset") == lost for f in man["failed"])


def test_unspecified_contents_mean_the_kinds_defaults(tmp_path, monkeypatch):
    from limbex import export
    from limbex.kinds import Job
    seen = []

    class Kind:
        CONTENTS = (("poses", {}, True), ("extras", {}, False))
        def plan(self, cat, e, o):
            return [Job("b", "b", 1, "x:y", {"out": None, "want": None})]
        def folder(self, e, o):
            return "unit"
    monkeypatch.setattr(export.kinds, "get", lambda kind: Kind())
    monkeypatch.setattr(export.kinds, "load", lambda cat, kind, key: object())
    monkeypatch.setattr(export, "_stale", lambda cat, b: False)

    class Sched:
        def run(self, jobs, progress, cancelled, **kw):
            seen.append(jobs[0].args["want"]); return []
    export.run(None, [{"kind": "identity", "key": "1"}], export.Options(), tmp_path / "out", Sched(), None, lambda: False, "t")
    assert seen == [["poses"]]


def test_incomplete_skeletons_from_the_post_pass_are_reported_not_listed_as_files(tmp_path, monkeypatch):
    from limbex.backend.scheduler import Result
    prob = {"skeleton": "spine/x.json", "missing": ["belt1"], "missing_pages": [], "no_atlas": False}

    class Kind:
        CONTENTS = ()
        def plan(self, cat, e, o):
            return [Job("b", "b", 1, "x:y", {"out": None})]
        def folder(self, e, o):
            return "unit"
        def finish(self, cat, e, base, o, conv, records=None):
            return [{"path": str(base / "spine" / "x.json"), "problem": prob}]
    monkeypatch.setattr(export.kinds, "get", lambda kind: Kind())
    monkeypatch.setattr(export.kinds, "load", lambda cat, kind, key: object())
    monkeypatch.setattr(export, "_stale", lambda cat, b: False)

    class Sched:
        def run(self, jobs, progress, cancelled, **kw):
            return [Result(jobs[0], True, {"files": [{"path": "x"}], "counts": {}}, None, 1)]
    r = export.run(None, [{"kind": "identity", "key": "1"}], export.Options(), tmp_path / "out", Sched(), None, lambda: False, "t")
    (f,) = [f for f in r["failed"] if f.get("code") == "spine_incomplete"]
    assert f["problem"] == prob and "belt1" in f["message"]


def test_selections_expand_to_what_they_reference_each_written_once(fake, tmp_path, monkeypatch):
    """A complete encounter export: a kind's expand() adds the entries it references (its map, its units); two
    stages sharing them export each shared entry once, in its own category's folder."""
    class Parent(FakeKind):
        KIND = "parent"

        @staticmethod
        def expand(db, e, want):
            return [("fake", "b"), ("fake", "c")] if "poses" in want else []

        @staticmethod
        def folder(e, options):
            return f"Parent/{e.key}"
    monkeypatch.setitem(kinds.REGISTRY, "parent", Parent)
    cat, bundles = fake
    cat.put_entities("parent", [(Entity("parent", k, {"en": k}, (i,), {"bundle": bundles[0]}), []) for i, k in enumerate(("p1", "p2"))])
    sel = [{"kind": "parent", "key": "p1"}, {"kind": "parent", "key": "p2"}, {"kind": "fake", "key": "c"}]
    r = export.run(cat, sel, export.Options(), tmp_path / "out", _sched(), None, lambda: False, "j9")
    keys = [(i["kind"], i["key"]) for i in json.loads((tmp_path / "out" / "limbex-manifest.json").read_text(encoding="utf-8"))["items"]]
    assert sorted(keys) == [("fake", "b"), ("fake", "c"), ("parent", "p1"), ("parent", "p2")] and r["written"] == 4
    assert export.plan(cat, sel, export.Options())["items"] == 4


def test_progress_reporting_never_fails_an_export(fake, tmp_path, monkeypatch):
    """Windows refuses to replace a file another process has open: the export child's progress file, read by the
    backend at that moment, made every export fail with an access-denied 'couldn't write' error (0.5.1rc1)."""
    import os as _os
    cat, _ = fake
    real = _os.replace

    def deny(a, b):
        if str(b).endswith(".json") and "progress" in str(b):
            raise PermissionError(13, "Access is denied")
        return real(a, b)
    monkeypatch.setattr(_os, "replace", deny)
    from limbex.backend import scheduler
    real_sched = scheduler.Scheduler
    monkeypatch.setattr(scheduler, "Scheduler", lambda *a, **k: real_sched(1, 8000, {}, executor=lambda n: ThreadPoolExecutor(n)))
    r = export.run_in_child(cat.path, SEL, {}, str(tmp_path / "out"), 8000, 1, None, "j8", str(tmp_path / "progress.json"),
                            str(tmp_path / "cancel"), "2022.3.0f1")
    assert r["written"] == 3 and not r["failed"]


def test_an_export_child_follows_available_memory_like_the_backend_did(fake, tmp_path, monkeypatch):
    """In its own process the export kept the budget it started with and never re-read what was available: on a laptop
    in use, free memory fell to 1.1 GB (0.5.1rc1). With an automatic budget the child re-reads available memory, and
    its own baseline comes off the top."""
    cat, _ = fake
    from limbex.backend import scheduler
    seen = {}
    real = scheduler.Scheduler

    def spy(*a, **k):
        s = real(1, a[1], {}, executor=lambda n: ThreadPoolExecutor(n))
        seen["s"] = s
        return s
    monkeypatch.setattr(scheduler, "Scheduler", spy)
    monkeypatch.setattr(scheduler, "available_mb", lambda: 10000)
    export.run_in_child(cat.path, SEL, {}, str(tmp_path / "out"), 5000, 1, None, "j9", str(tmp_path / "p.json"), str(tmp_path / "c"),
                        "2022.3.0f1", auto=True)
    s = seen["s"]
    assert s.refresh is not None and s.budget.total <= 5000 - export.CHILD_MB
    s.refresh()
    assert abs(s.budget.total - 0.6 * 10000) < 1  # follows what's available now


def test_defaults_give_modders_usable_animations_and_keep_raw_game_data_opt_in():
    """Beta feedback: default exports were mostly Unity dumps (clips/, timelines/) no animation tool reads.
    Animations are on by default, as one sprite sheet each (frame-by-frame PNGs only when chosen); raw data opt-in."""
    from limbex.kinds import identity, ego, _unit
    from limbex import identities
    on = lambda mod: {n for n, _, d in mod.CONTENTS if d}
    for mod in (identity, ego, _unit):
        assert "animations" in on(mod)
    assert "raw" not in on(identity) and "raw" in {n for n, _, _ in identity.CONTENTS}
    assert identities.GROUP["clips"] == "raw"
    import inspect
    from limbex import render
    assert '.get("format", "sheet")' in inspect.getsource(render.export_entity)


def test_sheets_come_with_aseprite_json_and_a_godot_spriteframes_sharing_one_pivot(tmp_path):
    """Modders without a Spine licence: every sheet gets Aseprite-style JSON (Godot, Phaser, Unity importers read it)
    and each character a SpriteFrames + AnimatedSprite2D scene; AtlasTexture margins align every action's pivot."""
    import json
    from PIL import Image
    from limbex import render
    entries = []
    for name, fw, fh, piv in (("Default", 100, 80, [40, 70]), ("S1", 160, 90, [60, 85])):
        d = tmp_path / "animations" / name; d.mkdir(parents=True)
        Image.new("RGBA", (fw * 2, fh)).save(d / "sheet.png")
        m = {"fps": 30, "frames": 2, "frame_size": [fw, fh], "pivot": piv, "sheet": [[0, 0, fw, fh], [fw, 0, fw, fh]]}
        render.write_aseprite(str(d), name, m)
        entries.append((name, str(d), m))
    render.write_godot(str(tmp_path / "animations"), entries)
    a = json.loads((tmp_path / "animations/S1/sheet.json").read_text())
    assert [f["frame"] for f in a["frames"]] == [{"x": 0, "y": 0, "w": 160, "h": 90}, {"x": 160, "y": 0, "w": 160, "h": 90}]
    assert a["meta"]["image"] == "sheet.png" and a["meta"]["frameTags"] == [{"name": "S1", "from": 0, "to": 1, "direction": "forward"}]
    t = (tmp_path / "animations/spriteframes.tres").read_text()
    assert 'path="S1/sheet.png"' in t and t.count("[sub_resource type=\"AtlasTexture\"") == 4
    assert "margin = Rect2(20, 15, 60, 15)" in t and "margin = Rect2(0, 0, 0, 5)" in t  # shared pivot (60, 85), canvas 160x95
    s = (tmp_path / "animations/animated_sprite.tscn").read_text()
    assert "centered = false" in s and "offset = Vector2(-60, -85)" in s


def test_big_animations_split_into_sheet_pages_no_side_over_8192(tmp_path, monkeypatch):
    """Hanafuda's S4 made a 19392x13920 sheet: Godot can't import a texture over 16384 and many GPUs stop at 8192."""
    import json
    from PIL import Image
    from limbex import render
    monkeypatch.setattr(render, "times", lambda clip, fps: list(range(10)))
    monkeypatch.setattr(render, "bounds", lambda ps: (-1500, -2000, 1500, 1000))  # 3000 x 3000 frames
    monkeypatch.setattr(render, "parts", lambda clip, t, scenery: [])
    monkeypatch.setattr(render, "compose", lambda clip, t, box, bg, sc: Image.new("RGBA", (3000, 3000)))
    files, m = render.write_sequence({"name": "S4"}, str(tmp_path), fmt="sheet")
    sizes = [Image.open(tmp_path / p).size for p in m["pages"]]
    assert m["pages"][0] == "sheet.png" and len(m["pages"]) == 3 and all(max(s) <= 8192 for s in sizes)
    assert len(m["sheet"]) == len(m["sheet_page"]) == 10 and m["sheet_page"][-1] == 2  # 2x2 frames of 3000 px a page
    assert json.loads((tmp_path / "sheet_2.json").read_text())["meta"]["image"] == "sheet_2.png"


def test_basic_loops_are_exported_as_actions():
    """Idle, move, guard, evade, damaged and dead are plain clips, not timeline actions: an export (and a Godot or
    StS2 rig) without an idle is useless. Other raw clips (skill bodies, 'Recorded') stay out."""
    from limbex import render
    clips = [{"name": n, "body": {}} for n in ("Ishmael_Hanafuda_Default", "Ishmael_Hanafuda_Move", "8_Ishmael_Base_Dead",
                                               "Ishmael_Hanafuda_S1", "Recorded")] + [{"name": "x", "action": "S1"}]
    assert [c["action"] for c in render.select(clips)] == ["Default", "Move", "Dead", "S1"]
    assert [c["action"] for c in render.select(clips, {"actions": ["Default"]})] == ["Default"]


def test_battle_animations_become_a_spine_rig_with_its_own_atlas(tmp_path):
    """StS2 loads characters as Spine (.atlas + .skel + pages). Limbus battle animation is whole-body poses swapped per
    frame plus layers with position, scale and on/off: a body slot keyed by attachment, a bone per layer."""
    import json
    from PIL import Image
    from limbex import render, spine
    f = {}
    for n, (w, h) in {"a": (40, 60), "b": (50, 60), "w": (10, 30)}.items():
        f[n] = str(tmp_path / f"{n}.png"); Image.new("RGBA", (w, h), (255, 0, 0, 255)).save(f[n])
    body = lambda n, t: {"file": f[n], "w": Image.open(f[n]).width, "h": 60, "px": 20, "py": 55, "t": t}  # noqa: E731
    clips = [{"action": "S1", "frames": [body("a", 0.0), body("b", 0.1)],
              "layers": [{"front": True, "renderer": "Weapon", "frames": [
                  {"t": 0.0, "on": True, "file": f["w"], "w": 10, "h": 30, "px": 5, "py": 25, "dx": 12, "dy": 8, "sx": -1, "sy": 2},
                  {"t": 0.1, "on": False}]}]},
             {"action": "Default", "frames": [body("a", 0.0)]}]
    out = tmp_path / "spine" / "battle"
    render.write_spine(clips, str(out), "hero")
    sk = json.loads((out / "hero.json").read_text())
    assert [s["name"] for s in sk["slots"]] == ["body", "Weapon"] and sk["skeleton"]["spine"].startswith("4.2")
    a = sk["animations"]["S1"]
    assert [k["name"] for k in a["slots"]["body"]["attachment"]] == ["f0", "f1"]
    assert [k.get("name") for k in a["slots"]["Weapon"]["attachment"]] == ["f2", None]
    assert a["bones"]["Weapon"]["translate"][0] == {"time": 0.0, "x": 12, "y": 8, "curve": "stepped"}
    assert a["bones"]["Weapon"]["scale"][0] == {"time": 0.0, "x": -1, "y": 2, "curve": "stepped"}
    att = sk["skins"][0]["attachments"]["body"]["f0"]
    assert att == {"x": 0.0, "y": 25.0, "width": 40, "height": 60}  # image centre from the pivot, y up
    assert set(sk["animations"]) == {"S1", "Default"}
    assert spine.check(str(tmp_path)) == []  # every attachment has its region, every page beside the atlas
    # re-rigging: Spine's Import Data reads the JSON with one image per attachment from "images"
    assert sk["skeleton"]["images"] == "./images/" and sorted(p.name for p in (out / "images").iterdir()) == ["f0.png", "f1.png", "f2.png"]
