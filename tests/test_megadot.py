"""MegaDot (MegaCrit's Godot 4.5.1 fork used by StS2) + spine-godot 4.2: limbex's converted skeletons load the way a
.tres pairs them. Runs only with the external runtime present, never in Git:
  LIMBEX_MEGADOT=<MegaDot binary>  LIMBEX_SPINE_GODOT=<the extension's bin/ folder>  [LIMBEX_DOTNET_ROOT=<.NET 8>]
plus the game env (fixtures are exported from the user's own install into a temp project)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

MEGADOT, EXT = os.environ.get("LIMBEX_MEGADOT"), os.environ.get("LIMBEX_SPINE_GODOT")
pytestmark = [pytest.mark.game, pytest.mark.skipif(not (MEGADOT and EXT and os.environ.get("LIMBEX_GAME")),
                                                   reason="MegaDot runtime / spine-godot extension / game not configured")]
HERE = Path(__file__).parent / "megadot"


def _project(tmp):
    p = tmp / "proj"
    p.mkdir()
    for f in ("project.godot", "check.gd", "roster.gd"):
        shutil.copy(HERE / f, p / f)
    shutil.copytree(EXT, p / "bin")
    return p


def _import(proj, timeout=1800):
    for _ in range(2):  # a fresh project registers the extension on the first pass, imports with its loaders on the second
        _godot(proj, "--import", timeout=timeout)


def _godot(proj, *args, timeout=1800):
    env = dict(os.environ, **({"DOTNET_ROOT": os.environ["LIMBEX_DOTNET_ROOT"]} if os.environ.get("LIMBEX_DOTNET_ROOT") else {}))
    r = subprocess.run([MEGADOT, "--headless", "--path", str(proj), *args], capture_output=True, text=True, timeout=timeout, env=env)
    return r.stdout + r.stderr


def _converted(cat, keys, out):
    from limbex import export, spine, unity
    from limbex.backend import scheduler
    from limbex.backend.lifetime import worker_init
    s = scheduler.Scheduler(min(16, os.cpu_count() or 2), scheduler.default_budget(), {}, initializer=worker_init,
                            initargs=(unity.use_cab_map, (cat.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
    export.run(cat, [{"kind": "identity", "key": k} for k in keys], export.Options(formats="converted", contents={"identity": ["spine_sd", "spine_art"]}),
               out, s, None, lambda: False, "t", spine.find_converter())


def test_hanafuda_pairing_report_reproduces_exactly(game_catalog, tmp_path):
    """Each skeleton loads with its own atlas; the illustration skeleton paired with the idle atlas (the reported StS2
    setup) fails, exactly as reported."""
    _converted(game_catalog, ["10813"], tmp_path / "x")
    proj = _project(tmp_path)
    (proj / "data").mkdir()
    for f in (tmp_path / "x").rglob("hanafuda_ishmael*"):
        if f.suffix in (".skel", ".atlas", ".png"):
            shutil.copy(f, proj / "data" / f.name)
    _import(proj)
    log = _godot(proj, "-s", "check.gd")
    assert "RESULT illustration + its own atlas: loaded=true" in log
    assert "RESULT SD idle + its own atlas: loaded=true" in log
    assert "RESULT illustration + idle atlas (the reported setup): loaded=false" in log


def test_every_identity_skeleton_loads(game_catalog, tmp_path):
    """The whole roster (380 skeletons on 2026-12-18): slow, exports every identity's Spine."""
    keys = [e["key"] for e in game_catalog.query("identity", {})]
    proj = _project(tmp_path)
    _converted(game_catalog, keys, proj / "roster")
    skels = sorted(str(p.relative_to(proj)).replace(os.sep, "/") for p in (proj / "roster").rglob("*.skel"))
    (proj / "roster.txt").write_text("\n".join(f"res://{s}" for s in skels), encoding="utf-8")
    _import(proj, timeout=3600)
    log = _godot(proj, "-s", "roster.gd", timeout=3600)
    assert f"ROSTER loaded {len(skels)} failed 0" in log and len(skels) >= 380, log[-2000:]


def test_spine_enemy_skeletons_load(game_catalog, tmp_path):
    """The Red Buddha and Jeanne's third phase (isSpineAnim 1), exported through the identity Spine pipeline and
    converted, load in the runtime like identities' skeletons."""
    from limbex import catalog, export, spine, unity
    from limbex.backend import scheduler
    from limbex.backend.lifetime import worker_init
    catalog.rebuild_entities(game_catalog, os.environ["LIMBEX_GAME"])
    proj = _project(tmp_path)
    s = scheduler.Scheduler(4, scheduler.default_budget(), {}, initializer=worker_init,
                            initargs=(unity.use_cab_map, (game_catalog.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
    export.run(game_catalog, [{"kind": "enemy", "key": k} for k in ("8505_RedBuddhaAppearance", "1522_JeanneAppearance")],
               export.Options(formats="converted", contents={"enemy": ["spine"]}), proj / "roster", s, None, lambda: False, "t",
               spine.find_converter())
    skels = sorted(str(p.relative_to(proj)).replace(os.sep, "/") for p in (proj / "roster").rglob("*.skel"))
    (proj / "roster.txt").write_text("\n".join(f"res://{x}" for x in skels), encoding="utf-8")
    _import(proj)
    log = _godot(proj, "-s", "roster.gd")
    assert skels and f"ROSTER loaded {len(skels)} failed 0" in log, log[-2000:]
