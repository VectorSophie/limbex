"""Against your own install only (never in CI or Git): pytest -m game, with LIMBEX_GAME / LIMBEX_CACHE set."""
import os
import time

import pytest

from conftest import CACHE, GAME

pytestmark = pytest.mark.game


def test_catalog_identities(game_catalog):
    ids = game_catalog.query("identity", {})
    assert len(ids) >= 199
    e = game_catalog.entity("identity", "10813")
    assert e["names"]["kr"] and e["data"]["sinner"] == 8
    assert {"facet": "association", "value": "JEONG_OFFICE"} in [{k: f[k] for k in ("facet", "value")} for f in e["facets"]]
    assert [r["key"] for r in game_catalog.query("identity", {"sinner": ["8"]})][0].startswith("108")


def test_catalog_warm_rescan_is_fast(game_catalog):
    t = time.time()
    r = game_catalog.scan(CACHE, GAME, procs=os.cpu_count() or 2)
    assert r["changed"] == 0 and time.time() - t < 3
