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


def test_skin_extract_finds_all(game_catalog, tmp_path):
    from limbex import skin
    r = skin.extract(game_catalog, tmp_path)
    assert r["missing"] == []
    assert (tmp_path / "ui" / "tooltip_title.png").is_file() and (tmp_path / "fonts" / "Mikodacs.otf").is_file()


def test_thumb_10813(game_catalog, tmp_path):
    from PIL import Image
    from limbex import preview
    f = preview.thumb(game_catalog, "identity", "10813", tmp_path)
    assert f and max(Image.open(f).size) <= 256
    assert preview.thumb(game_catalog, "identity", "10813", tmp_path) == f  # cached


def test_anim_10813_s3_has_12_frames(game_catalog, tmp_path):
    from limbex import preview
    a = preview.anim(game_catalog, "identity", "10813", tmp_path)
    s3 = next(c for c in a["clips"] if c["name"].endswith("_S3"))
    assert len(s3["frames"]) == 12 and all(os.path.exists(f["file"]) for f in s3["frames"] if f["file"])
    assert a["clips"][0]["name"].endswith("Default")
