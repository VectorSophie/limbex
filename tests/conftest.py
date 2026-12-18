import os
from pathlib import Path

import pytest

GAME, CACHE = os.environ.get("LIMBEX_GAME"), os.environ.get("LIMBEX_CACHE")


def pytest_configure(config):
    config.addinivalue_line("markers", "game: needs your own Limbus Company install (LIMBEX_GAME, LIMBEX_CACHE)")


def pytest_collection_modifyitems(config, items):
    if not (GAME and CACHE):
        skip = pytest.mark.skip(reason="set LIMBEX_GAME and LIMBEX_CACHE to run tests against your own install")
        for it in items:
            if "game" in it.keywords:
                it.add_marker(skip)


@pytest.fixture(scope="session")
def game_catalog():
    """One catalog for every game test, kept between runs (LIMBEX_TEST_APPDIR) so only the first run is cold."""
    from limbex import catalog, paths, unity
    d = Path(os.environ.get("LIMBEX_TEST_APPDIR") or Path.home() / ".cache" / "limbex-test")
    v = unity.set_unity_version(paths.game_data(GAME))
    cat = catalog.Catalog(d / "catalog.sqlite")
    cat.scan(CACHE, GAME, procs=max(1, (os.cpu_count() or 2) - 1), unity_version=v)
    unity.use_cab_map(cat.cab_map(), v)
    catalog.rebuild_entities(cat, GAME)
    return cat


@pytest.fixture(autouse=True)
def no_real_install(request, monkeypatch, tmp_path_factory):
    """Unit tests must not find the Limbus install of the machine they run on (a dev's Windows laptop has one)."""
    if request.node.get_closest_marker("game"):
        return
    from limbex import paths
    monkeypatch.setattr(paths, "steam_roots", lambda: [])
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path_factory.mktemp("localappdata") / "Local"))
