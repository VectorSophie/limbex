"""UnityPy helpers: version setup, saving any asset to disk, and loading bundles whose sprites point into other bundles."""
import json
import os
import re
import sys
import warnings


warnings.filterwarnings("ignore", module="UnityPy")


def __getattr__(name):
    """`unity.UnityPy` imports UnityPy on first use: it costs ~0.5 s, and the backend's first replies (status, kinds)
    and every module that merely imports this one shouldn't pay it."""
    if name == "UnityPy":
        import UnityPy
        globals()["UnityPy"] = UnityPy
        return UnityPy
    raise AttributeError(name)


def _upy():
    return __getattr__("UnityPy") if "UnityPy" not in globals() else globals()["UnityPy"]
CAB_MAP = {}  # "cab-<hash>" -> bundle path; filled by use_cab_map() in every process


def set_unity_version(game_data_dir):
    """Cache bundles have their Unity version stripped; read it from the game's globalgamemanagers."""
    env = _upy().load(os.path.join(str(game_data_dir), "globalgamemanagers"))
    version = next(f.unity_version for f in env.files.values())
    _upy().config.FALLBACK_UNITY_VERSION = version
    return version


PNG_LEVELS = {"fast": 1, "balanced": 6, "small": 9}  # zlib level; all lossless. fast ≈3x quicker, ≈19% bigger than balanced
PNG_LEVEL = 1


def use_cab_map(cab_map, unity_version, png="fast"):
    """Worker initializer (Windows starts fresh processes, so module state must be set again)."""
    global PNG_LEVEL
    PNG_LEVEL = PNG_LEVELS[png]
    CAB_MAP.clear(); CAB_MAP.update(cab_map)
    _upy().config.FALLBACK_UNITY_VERSION = unity_version


def load(path):
    return _upy().load(str(path))


def release_memory():
    """Loaded bundles live in reference cycles (Environment <-> files), freed only by the cycle collector; a reused
    worker otherwise keeps its last unit's peak (2.5 GB for Hanafuda). Then hand freed heap back to the OS."""
    import gc
    gc.collect()
    if sys.platform.startswith("linux"):
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except (OSError, AttributeError):  # not glibc
            pass
    trim_working_set()


def trim_working_set():
    """Windows: move this process's pages to the standby list. Mapped bundle files otherwise stay in the working set
    and count as in use (preview workers showed 2.4 GB for 0.77 GB private); on standby they still serve as cache but
    count as available to every other program."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.SetProcessWorkingSetSize.argtypes = [wintypes.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
        k32.SetProcessWorkingSetSize(k32.GetCurrentProcess(), ctypes.c_size_t(-1), ctypes.c_size_t(-1))
    except (OSError, AttributeError):
        pass


MISSING = re.compile(r"(?i)\b(cab-[0-9a-f]{32})\b")


def read(o, fn=lambda o: o.read()):
    """fn(o), loading the bundle that holds a referenced file if it isn't loaded yet (a few tries)."""
    for _ in range(4):
        try:
            return fn(o)
        except FileNotFoundError as e:
            m = MISSING.search(str(e))
            dep = CAB_MAP.get(m[1].lower()) if m else None
            if not dep:
                raise
            o.assets_file.environment.load_file(dep, is_dependency=True)
    return fn(o)


def save(o, path):
    """Sprite/Texture2D -> .png, TextAsset -> .atlas / .json / .bin, AnimationClip -> .json. Never overwrites."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    t = o.type.name
    if t == "TextAsset":
        data = read(o).m_Script
        data = data.encode("utf-8", "surrogateescape") if isinstance(data, str) else data
        head = data.lstrip()[:400].splitlines()
        if path.endswith(".atlas") or len(head) > 1 and head[0].strip().lower().endswith((b".png", b".jpg")) and head[1].startswith(b"size:"):
            path, ext = path.removesuffix(".atlas"), ".atlas"  # some atlases are named without the extension
        else:
            ext = ".json" if data.lstrip()[:1] == b"{" else ".bin"
            path = path.removesuffix(ext)
    elif t == "AnimationClip":
        data, ext = json.dumps(read(o, lambda o: o.read_typetree()), default=str).encode(), ".json"
    else:
        data, ext = None, ".png"
    f = path + ext
    if os.path.exists(f):  # same name twice in one bundle: keep both
        f = f"{path}_{o.path_id}{ext}"
    if data is None:
        read(o, lambda o: o.read().image).save(f, compress_level=PNG_LEVEL)
    else:
        with open(f, "wb") as fh:
            fh.write(data)
    return f


def safe_name(o):
    return re.sub(r"[^\w.\-]", "_", o.peek_name() or str(o.path_id))
