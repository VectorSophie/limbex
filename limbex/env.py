"""Environment detection for the app: where the game, its download cache and its languages are, and what to tell
the user when something is missing."""
import sys
from pathlib import Path

from . import paths

FIX = {
    "game_not_found": "Limbus Company wasn't found. Choose its folder: in Steam, right-click Limbus Company > Manage > Browse local files.",
    "cache_not_found": "The game's downloaded data wasn't found. Open Limbus Company once and let it finish downloading, then rescan, or choose the folder (usually AppData\\LocalLow\\Unity\\ProjectMoon_LimbusCompany).",
    "cache_empty": "The game's data folder is empty. Open Limbus Company once and let it finish downloading, then rescan.",
    "ok": "",
}


def detect(config):
    game = config.get("game_dir")
    game = Path(game) if game and paths.game_ok(game) else paths.find_game()
    cache = config.get("cache_dir")
    if not (cache and paths.cache_ok(cache)):
        cache_empty = bool(cache) and Path(cache).is_dir()
        cache = paths.find_cache(game)
    else:
        cache_empty = False
    roots = paths.steam_roots()
    langs = []
    if game:
        ld = paths.localize_dir(game)
        langs = sorted(p.name for p in ld.iterdir() if p.is_dir() and p.name in ("en", "kr", "jp")) if ld.is_dir() else []
    status = "ok" if game and cache else "game_not_found" if not game else "cache_empty" if cache_empty else "cache_not_found"
    return {"game": str(game) if game else None, "cache": str(cache) if cache else None, "langs": langs,
            "steam": str(roots[0]) if roots else None, "platform": sys.platform, "status": status, "fix": FIX[status]}
