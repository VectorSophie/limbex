"""Incremental reconstruction: an update rebuilds exactly the categories whose recorded inputs changed (asset queries
matching changed rows, localization, install files, the categories they read), publishes in one transaction, and
keeps everything else (entities, previews) as it was."""
import os

import pytest

from limbex import catalog, index, kinds
from limbex.kinds import Entity

ROWS = {}   # bundle path -> [(type, name, container)]
BUILT = []  # kinds built, in order


def _scan(path):
    return ([(path, i + 1, t, n, c) for i, (t, n, c) in enumerate(ROWS.get(path, []))], [], [])


def _kind(name, build, loc=()):
    class K:
        KIND, STATIC, LOC_TABLES, FACETS = name, (), loc, ()

        @staticmethod
        def entities(static, loc, cat=None):
            BUILT.append(name)
            return build(cat, loc)

        @staticmethod
        def facets(e):
            return []
    return K


KA = _kind("ka", lambda cat, loc: [Entity("ka", r[3], {"en": r[3]}, (r[3],), {}) for r in cat.select(type="GameObject", name_glob="a*")])
KB = _kind("kb", lambda cat, loc: [Entity("kb", r[3], {"en": r[3]}, (r[3],), {}) for r in cat.select(type="Sprite", container_glob="x/*")])
KC = _kind("kc", lambda cat, loc: [Entity("kc", "c", {"en": f"{len(cat.query('ka', {}))} a"}, ("c",), {})])
KL = _kind("kl", lambda cat, loc: [Entity("kl", str(k), {"en": v["name"]}, (str(k),), {}) for k, v in loc.get("en", {}).get("T", {}).items()],
           loc=("T",))


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "_scan", _scan)
    monkeypatch.setattr(kinds, "REGISTRY", {"ka": KA, "kb": KB, "kc": KC, "kl": KL})
    ROWS.clear(); BUILT.clear()
    cache, game = tmp_path / "cache", tmp_path / "game"
    loc = game / "LimbusCompany_Data" / "Assets" / "Resources_moved" / "Localize" / "en"
    loc.mkdir(parents=True)
    (loc / "EN_T.json").write_text('{"dataList": [{"id": 1, "name": "one"}]}', encoding="utf-8")
    paths = {}
    for k, rows in {"g": [("GameObject", "a1", ""), ("GameObject", "a2", "")], "s": [("Sprite", "x1", "x/1.png")],
                    "other": [("Sprite", "y", "y/1.png")]}.items():
        d = cache / k / "v"; d.mkdir(parents=True)
        (d / "__data").write_bytes(b"x")
        paths[k] = str(d / "__data"); ROWS[paths[k]] = rows
    cat = catalog.Catalog(tmp_path / "c.sqlite")

    def update():
        BUILT.clear()
        cat.scan(cache, None, procs=1)
        return catalog.rebuild_entities(cat, str(game))
    assert set(update()) >= {"ka", "kb", "kc", "kl"} and BUILT == ["ka", "kb", "kc", "kl"]
    return cat, update, paths, loc, cache


def _touch(p, rows=None):
    if rows is not None:
        ROWS[p] = rows
    st = os.stat(p)
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))


def test_nothing_changed_rebuilds_nothing(setup):
    cat, update, *_ = setup
    assert not update() and BUILT == []


def test_a_changed_bundle_rebuilds_only_the_categories_that_read_its_assets(setup):
    cat, update, paths, *_ = setup
    _touch(paths["s"], [("Sprite", "x1", "x/1.png"), ("Sprite", "x2", "x/2.png")])
    assert set(update()) - {"_events"} == {"kb"} and BUILT == ["kb"]
    assert [e["key"] for e in cat.query("kb", {})] == ["x1", "x2"] and len(cat.query("ka", {})) == 2


def test_a_category_reading_another_rebuilds_with_it(setup):
    cat, update, paths, *_ = setup
    _touch(paths["g"], [("GameObject", "a1", "")])
    assert set(update()) - {"_events"} == {"ka", "kc"} and BUILT == ["ka", "kc"]
    assert cat.query("kc", {})[0]["names"]["en"] == "1 a"


def test_a_bundle_nothing_reads_rebuilds_nothing(setup):
    cat, update, paths, *_ = setup
    _touch(paths["other"], [("Sprite", "y", "y/1.png"), ("Sprite", "y2", "y/2.png")])
    assert not update() and BUILT == []


def test_removed_and_added_bundles(setup):
    cat, update, paths, loc, cache = setup
    os.remove(paths["g"])
    assert set(update()) - {"_events"} == {"ka", "kc"} and cat.query("ka", {}) == []
    d = cache / "new" / "v"; d.mkdir(parents=True); (d / "__data").write_bytes(b"x")
    ROWS[str(d / "__data")] = [("Sprite", "x9", "x/9.png")]
    assert set(update()) - {"_events"} == {"kb"} and "x9" in [e["key"] for e in cat.query("kb", {})]


def test_localization_rebuilds_only_its_readers(setup):
    cat, update, paths, loc, cache = setup
    (loc / "EN_T.json").write_text('{"dataList": [{"id": 1, "name": "uno"}]}', encoding="utf-8")
    assert set(update()) - {"_events"} == {"kl"} and cat.query("kl", {})[0]["names"]["en"] == "uno"


def test_an_interrupted_update_publishes_nothing_and_is_redone(setup, monkeypatch):
    cat, update, paths, *_ = setup
    _touch(paths["g"], [("GameObject", "a1", "")])
    monkeypatch.setattr(KC, "entities", staticmethod(lambda static, loc, cat=None: 1 / 0))
    with pytest.raises(ZeroDivisionError):
        update()
    assert len(cat.query("ka", {})) == 2  # still the previous catalog, all of it
    monkeypatch.undo()  # KC builds again (REGISTRY and the scanner too: put them back)
    monkeypatch.setattr(index, "_scan", _scan)
    monkeypatch.setattr(kinds, "REGISTRY", {"ka": KA, "kb": KB, "kc": KC, "kl": KL})
    BUILT.clear()
    assert set(catalog.rebuild_entities(cat, cat.meta("game"))) - {"_events"} == {"ka", "kc"} and len(cat.query("ka", {})) == 1


def test_new_limbex_code_rebuilds_everything(setup, monkeypatch):
    cat, update, *_ = setup
    monkeypatch.setattr(catalog, "_code_sig", lambda: "other")
    assert set(update()) >= {"ka", "kb", "kc", "kl"}


def test_a_first_build_publishes_category_by_category_the_opened_one_first(tmp_path, monkeypatch):
    """First launch: after the shared bundle index, each category is committed as it finishes, so the window can open
    it while the rest build; the category the user opened goes first, after the categories it reads (AFTER)."""
    monkeypatch.setattr(index, "_scan", _scan)
    visible = []

    class KCa(KC):
        AFTER = ("ka",)
    monkeypatch.setattr(kinds, "REGISTRY", {"ka": KA, "kb": KB, "kc": KCa, "kl": KL})
    ROWS.clear(); BUILT.clear()
    cache = tmp_path / "cache"; d = cache / "g" / "v"; d.mkdir(parents=True); (d / "__data").write_bytes(b"x")
    ROWS[str(d / "__data")] = [("GameObject", "a1", "")]
    game = tmp_path / "game"; game.mkdir()
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    cat.scan(cache, None, procs=1)
    other = catalog.Catalog(tmp_path / "c.sqlite")  # the window's connection

    def on_kind(kind, state):
        if state == "ready":
            visible.append(sorted(other.counts()["entities"]))
    catalog.rebuild_entities(cat, str(game), publish_each=True, focus=lambda: "kc", on_kind=on_kind)
    assert BUILT[:2] == ["ka", "kc"]           # the opened category, right after what it reads
    assert visible[0] == ["ka"] and visible[1] == ["ka", "kc"]  # usable one by one


def test_a_catalog_from_0_5_0_rebuilds_once_then_goes_incremental(setup):
    """0.5.0 catalogs have entities but no dependency records: the first update rebuilds everything once."""
    cat, update, paths, *_ = setup
    with cat.lock, cat.db:
        cat.db.execute("DELETE FROM entity_dep"); cat.db.execute("DELETE FROM meta WHERE k IN ('entity_code', 'entity_inputs')")
    assert set(update()) >= {"ka", "kb", "kc", "kl"}
    _touch(paths["s"], [("Sprite", "x1", "x/1.png")])
    assert set(update()) - {"_events"} == {"kb"}
