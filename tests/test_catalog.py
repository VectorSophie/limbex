import os

from limbex import catalog, index
from limbex.kinds import Entity, Facet


def _bundles(tmp_path, n):
    out = []
    for i in range(n):
        d = tmp_path / "cache" / f"h{i}" / "v"
        d.mkdir(parents=True)
        (d / "__data").write_bytes(b"x" * (i + 1))
        out.append(str(d / "__data"))
    return out


def _cab(path):
    return f"cab-{hash(path) & 0xffff:x}"


def _fake_scan(path, deps=()):
    return ([(path, 1, "Sprite", os.path.basename(os.path.dirname(os.path.dirname(path))), "Assets/x.png")],
            [(_cab(path), path)], [(path, d) for d in deps])


def test_dep_bytes_counts_direct_references(tmp_path, monkeypatch):
    files = _bundles(tmp_path, 4)  # sizes 1, 2, 3, 4 bytes
    links = {files[0]: [_cab(files[1]), _cab(files[2]), _cab(files[0])], files[1]: [_cab(files[3])], files[2]: ["cab-unknown"]}
    monkeypatch.setattr(index, "_scan", lambda p: _fake_scan(p, links.get(p, ())))
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    cat.scan(tmp_path / "cache", None, procs=1)
    # direct references only: a dependency's own dependencies load only if an object points there (measured:
    # following the chain estimated 5-15 GB for units that peak at 2.5 GB)
    assert cat.dep_bytes(files[0]) == 2 + 3
    assert cat.dep_bytes(files[1]) == 4 and cat.dep_bytes(files[3]) == 0


def test_scan_incremental(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "_scan", _fake_scan)
    files = _bundles(tmp_path, 3)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    assert cat.scan(tmp_path / "cache", None, procs=1) == {"changed": 3, "failed": 0, "total": 3}
    assert cat.scan(tmp_path / "cache", None, procs=1) == {"changed": 0, "failed": 0, "total": 3}
    os.utime(files[0], ns=(1, 1))
    assert cat.scan(tmp_path / "cache", None, procs=1)["changed"] == 1
    os.remove(files[1])
    assert cat.scan(tmp_path / "cache", None, procs=1)["total"] == 2
    assert {r[0] for r in cat.select(type="Sprite")} == {files[0], files[2]}
    assert len(cat.cab_map()) == 2


def test_query_facets(tmp_path):
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    ents = [Entity("identity", "10813", {"en": "Jeong's Office Rep", "kr": "정사무소 대표"}, (8, 10813), {}),
            Entity("identity", "10801", {"en": "LCB Sinner", "kr": "LCB 수감자"}, (8, 10801), {}),
            Entity("identity", "10701", {"en": "LCB Sinner", "kr": "LCB 수감자"}, (7, 10701), {})]
    facets = {"10813": [Facet("sinner", "8", {"en": "Ishmael"})], "10801": [Facet("sinner", "8", {"en": "Ishmael"})],
              "10701": [Facet("sinner", "7", {"en": "Heathcliff"})]}
    cat.put_entities("identity", [(e, facets[e.key]) for e in ents])
    assert [r["key"] for r in cat.query("identity", {"sinner": ["8"]})] == ["10801", "10813"]
    assert [r["key"] for r in cat.query("identity", {}, search="정사")] == ["10813"]
    assert [r["key"] for r in cat.query("identity", {}, search="lcb")] == ["10701", "10801"]
    r = cat.entity("identity", "10813")
    assert r["names"]["kr"] == "정사무소 대표" and r["facets"][0]["value"] == "8"


def test_preview_invalidated_on_sig_change(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "_scan", _fake_scan)
    files = _bundles(tmp_path, 1)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    cat.scan(tmp_path / "cache", None, procs=1)
    t = tmp_path / "t.png"
    t.write_bytes(b"png")
    cat.preview_put("identity", "10813", "thumb", str(t), [files[0]])
    assert cat.preview_get("identity", "10813", "thumb") == str(t)
    with open(files[0], "ab") as f:
        f.write(b"more")
    cat.scan(tmp_path / "cache", None, procs=1)
    assert cat.preview_get("identity", "10813", "thumb") is None


def test_scan_plain_assets_file(monkeypatch):
    """Install .assets files (where the fonts live) list their files with int keys, not cab names."""
    class O:
        path_id, type = 5, type("T", (), {"name": "Font"})

        def peek_name(self):
            return "Mikodacs"

    class Env:
        file = type("F", (), {"files": {0: object(), 1: object()}})()
        container = {}
        objects = [O()]

    monkeypatch.setattr(index.unity, "load", lambda p: Env())
    rows, cabs, deps = index._scan("/g/resources.assets")
    assert rows == [("/g/resources.assets", 5, "Font", "Mikodacs", "")] and cabs == [] and deps == []


def test_scanner_version_change_rescans_all(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "_scan", _fake_scan)
    _bundles(tmp_path, 2)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    cat.scan(tmp_path / "cache", None, procs=1)
    monkeypatch.setattr(index, "VERSION", index.VERSION + 1)
    assert cat.scan(tmp_path / "cache", None, procs=1)["changed"] == 2


# ── simulated game updates and failures (no game needed)

def _assets(cat):
    return sorted(cat.db.execute("SELECT bundle, name FROM asset"))


def test_game_update_with_schema_bump_removes_deleted_bundles(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "_scan", _fake_scan)
    files = _bundles(tmp_path, 3)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    cat.scan(tmp_path / "cache", None, procs=1)
    os.remove(files[1])                                     # the game update deletes a bundle...
    monkeypatch.setattr(index, "VERSION", index.VERSION + 1)  # ...in the same week limbex's index format changes
    cat.scan(tmp_path / "cache", None, procs=1)
    assert [b for b, _ in _assets(cat)] == [files[0], files[2]]
    assert files[1] not in cat.cab_map().values()
    assert not cat.db.execute("SELECT 1 FROM dep WHERE bundle=?", (files[1],)).fetchone()


def test_renamed_and_modified_bundles(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "_scan", _fake_scan)
    files = _bundles(tmp_path, 2)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    cat.scan(tmp_path / "cache", None, procs=1)
    new = tmp_path / "cache" / "h9" / "v"; new.mkdir(parents=True)
    os.rename(files[0], new / "__data")                     # renamed (moved to another hash folder)
    with open(files[1], "ab") as f:
        f.write(b"more")                                    # modified in place
    r = cat.scan(tmp_path / "cache", None, procs=1)
    assert r["changed"] == 2
    assert {b for b, _ in _assets(cat)} == {str(new / "__data"), files[1]}


def test_failed_bundle_is_retried_not_marked_indexed(tmp_path, monkeypatch):
    files = _bundles(tmp_path, 2)
    def flaky(p):
        if p == files[1]:
            return [(p, 0, "ERROR", "MemoryError: ", "")], [], []
        return _fake_scan(p)
    monkeypatch.setattr(index, "_scan", flaky)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    r = cat.scan(tmp_path / "cache", None, procs=1)
    assert r["failed"] == 1 and cat.state()["complete"] is False
    assert cat.state()["errors"] == [(files[1], "MemoryError: ")]
    assert cat.bundle_sig(files[1]) is None and not cat.db.execute("SELECT 1 FROM asset WHERE type='ERROR'").fetchone()
    monkeypatch.setattr(index, "_scan", _fake_scan)          # memory freed: an ordinary rescan recovers
    assert cat.scan(tmp_path / "cache", None, procs=1)["changed"] == 1
    assert cat.state() == {"complete": True, "pending": 0, "errors": []}


def test_interrupted_scan_keeps_a_consistent_catalog_and_resumes(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "_scan", _fake_scan)
    files = _bundles(tmp_path, 4)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    cat.scan(tmp_path / "cache", None, procs=1)
    for f in files:
        with open(f, "ab") as fh:
            fh.write(b"!")                                  # a game update touches everything
    seen = []

    def dies(p):
        if len(seen) == 2:
            raise KeyboardInterrupt                         # power cut / kill / cancel mid-scan
        seen.append(p)
        return _fake_scan(p)
    monkeypatch.setattr(index, "_scan", dies)
    try:
        cat.scan(tmp_path / "cache", None, procs=1)
    except KeyboardInterrupt:
        pass
    cat = catalog.Catalog(tmp_path / "c.sqlite")            # reopened after the crash
    assert len(_assets(cat)) == 4                            # every bundle still has its (old or new) rows
    assert cat.state()["complete"] is False and cat.state()["pending"] == 2
    calls = []
    monkeypatch.setattr(index, "_scan", lambda p: calls.append(p) or _fake_scan(p))
    cat.scan(tmp_path / "cache", None, procs=1)
    assert len(calls) == 2 and cat.state()["complete"] is True   # resumes: only the two not yet rescanned


def test_header_loader_refuses_what_it_does_not_cover(tmp_path):
    import pytest
    from limbex import bundlehead
    for name, data in {"empty": b"", "assets": b"\0" * 64, "web": b"UnityWeb\0" + b"\0" * 64,
                       "short": b"UnityFS\0\0\0\0\x08", "junk": b"UnityFS\0" + os.urandom(4096)}.items():
        f = tmp_path / name; f.write_bytes(data)
        with pytest.raises(bundlehead.Unsupported):
            bundlehead.load(str(f))
    with pytest.raises(bundlehead.Unsupported):
        bundlehead.load(str(tmp_path / "missing"))


def _sched(budget=8000):
    from concurrent.futures import ThreadPoolExecutor
    from limbex.backend import scheduler
    return scheduler.Scheduler(4, budget, executor=lambda n: ThreadPoolExecutor(n))


def test_scheduled_scan_stores_as_it_goes_and_reports_failures(tmp_path, monkeypatch):
    files = _bundles(tmp_path, 5)
    stored = []
    def scan(path):
        if path == files[2]:
            raise MemoryError("worker ran out")
        return _fake_scan(path)
    monkeypatch.setattr(index, "_scan", scan)
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    real = cat.store_scan
    monkeypatch.setattr(cat, "store_scan", lambda *a: stored.append(a[0]) or real(*a))
    prog = []
    r = cat.scan_with(_sched(), tmp_path / "cache", None, progress=lambda d, t: prog.append((d, t)))
    assert r == {"changed": 5, "failed": 1, "total": 5}
    assert sorted(stored) == sorted(files) and prog[-1] == (5, 5)
    st = cat.state()
    assert st["errors"][0][0] == files[2] and "MemoryError" in st["errors"][0][1] and not st["complete"]


def test_scheduled_scan_cancel_keeps_what_finished(tmp_path, monkeypatch):
    import time
    files = _bundles(tmp_path, 12)
    monkeypatch.setattr(index, "_scan", lambda path: (time.sleep(0.05), _fake_scan(path))[1])
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    done = []
    cat.scan_with(_sched(), tmp_path / "cache", None, progress=lambda d, t: done.append(d), cancelled=lambda: len(done) >= 5)
    n = cat.counts()["bundles"]
    assert 0 < n < 12 and cat.state()["pending"] == 12 - n


def test_scan_estimate_comes_from_the_header(tmp_path):
    from limbex import bundlehead
    f = tmp_path / "plain.assets"; f.write_bytes(b"\0" * 2_000_000)
    assert catalog.scan_mb(str(f)) >= 2 * 2  # not a bundle: the full loader, sized by the file
