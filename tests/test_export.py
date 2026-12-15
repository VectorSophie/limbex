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
