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
    assert cat.scan(tmp_path / "cache", None, procs=1) == {"changed": 3, "total": 3}
    assert cat.scan(tmp_path / "cache", None, procs=1) == {"changed": 0, "total": 3}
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
