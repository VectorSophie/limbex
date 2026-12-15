"""Find the Limbus Company install and its download cache. Default: Windows + Steam. Also: Linux Steam (Proton),
Flatpak Steam, and folders copied over from another PC. Everything can be overridden with --game / --cache."""
import os
import re
import sys
from pathlib import Path

APP_ID = "1973530"
INSTALL_DIR = "Limbus Company"
CACHE_DIR = "ProjectMoon_LimbusCompany"  # Unity's download cache: <LocalLow>/Unity/ProjectMoon_LimbusCompany


def game_ok(p):
    return (game_data(p) / "globalgamemanagers").is_file()


def cache_ok(p):
    p = Path(p)
    return p.is_dir() and any(p.glob("*/*/__data"))


def steam_roots():
    """Steam install folders this machine might have."""
    roots = []
    if sys.platform == "win32":
        try:
            import winreg
            for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                              (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        for name in ("SteamPath", "InstallPath"):
                            try:
                                roots.append(winreg.QueryValueEx(k, name)[0])
                            except OSError:
                                pass
                except OSError:
                    pass
        except ImportError:
            pass
        roots += [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
    else:
        h = Path.home()
        roots += [h / ".steam/steam", h / ".local/share/Steam", h / ".var/app/com.valvesoftware.Steam/.local/share/Steam"]
    return [Path(r) for r in dict.fromkeys(map(str, roots)) if Path(r).is_dir()]


def steam_libraries(root):
    """All library folders listed in a Steam install's libraryfolders.vdf (plus the install itself)."""
    libs = [Path(root)]
    vdf = Path(root) / "steamapps" / "libraryfolders.vdf"
    if vdf.is_file():
        for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(errors="replace")):
            libs.append(Path(m[1].replace("\\\\", "\\")))
    return list(dict.fromkeys(libs))


def find_game():
    for root in steam_roots():
        for lib in steam_libraries(root):
            p = lib / "steamapps" / "common" / INSTALL_DIR
            if game_ok(p):
                return p
    if sys.platform == "win32":  # Steam not registered: try a library folder on every drive
        for d in "CDEFGHIJ":
            for p in (Path(f"{d}:/SteamLibrary/steamapps/common/{INSTALL_DIR}"),
                      Path(f"{d}:/Steam/steamapps/common/{INSTALL_DIR}")):
                if game_ok(p):
                    return p
    return None


def find_cache(game=None):
    cands = []
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        cands.append(Path(local).parent / "LocalLow" / "Unity" / CACHE_DIR)
    else:  # Proton keeps a Windows user folder per game
        for root in steam_roots():
            for lib in steam_libraries(root):
                cands.append(lib / f"steamapps/compatdata/{APP_ID}/pfx/drive_c/users/steamuser/AppData/LocalLow/Unity/{CACHE_DIR}")
    if game:  # copied next to the game folder, e.g. both unpacked from tar files
        g = Path(game)
        cands += [g.parent / CACHE_DIR, g.parent / "cache" / CACHE_DIR, g / CACHE_DIR]
    return next((p for p in cands if cache_ok(p)), None)


def game_data(game):
    """Accept the install folder or LimbusCompany_Data itself."""
    g = Path(game)
    return g if g.name == "LimbusCompany_Data" else g / "LimbusCompany_Data"


def bank_dirs(game):
    """FMOD sound banks: shipped with the game (downloaded banks would sit in LocalLow, not seen so far)."""
    d = game_data(game) / "StreamingAssets" / "Assets" / "Sound" / "FMODBuilds" / "Desktop"
    return [d] if d.is_dir() else []


def localize_dir(game):
    return game_data(game) / "Assets" / "Resources_moved" / "Localize"


def default_output():
    desk = Path.home() / "Desktop"
    return (desk if desk.is_dir() else Path.home()) / "LimbusExtract"


def data_dir(base):
    """The folder limbex keeps its data in: base, unless Settings moved it (cache_dir_override in base/config.json)."""
    import json
    try:
        o = json.loads((Path(base) / "config.json").read_text(encoding="utf-8")).get("cache_dir_override")
    except (OSError, ValueError):
        o = None
    return Path(o) if o else Path(base)


def app_dir(config=None):
    """Where limbex keeps its catalog, previews, skin and settings. Overridable (Settings > cache location)."""
    o = (config or {}).get("cache_dir_override")
    if o:
        return Path(o)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "limbex"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "limbex"
