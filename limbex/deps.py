"""External programs limbex uses but doesn't own: vgmstream-cli (audio, ISC, shipped in packages) and the Spine
converter (PolyForm Noncommercial: never shipped, downloaded to the user's app folder only after they agree)."""
import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

from . import spine

VGM = "vgmstream-cli" + (".exe" if sys.platform == "win32" else "")
# packaged: <root>/python/... + <root>/tools/ ; dev: <repo>/tools/bin
ROOTS = [Path(sys.executable).resolve().parent.parent / "tools", Path(sys.executable).resolve().parent / "tools",
         spine.REPO / "tools" / "bin"]


class ConsentRequired(Exception):
    pass


class ChecksumMismatch(Exception):
    pass


def _find(name, extra=()):
    for d in (*extra, *ROOTS):
        for p in (Path(d) / name, Path(d) / "vgmstream" / name):
            if p.is_file():
                return str(p)
    return shutil.which(name)


def vgmstream():
    return _find(VGM)


def converter(config, app_dir):
    """-> (argv prefix, source) or (None, None)."""
    if config.get("converter_path") and (c := spine.find_converter(config["converter_path"])):
        return c, "manual"
    exe = Path(app_dir) / "tools" / "SpineSkeletonDataConverter.exe"
    if exe.is_file() and (sys.platform == "win32" or shutil.which("wine")):
        return spine.find_converter(str(exe)), "download"
    c = spine.find_converter()
    return (c, "wine" if c[0] == "wine" else "build") if c else (None, None)


def status(config, app_dir):
    v = vgmstream()
    c, src = converter(config, app_dir)
    return {"vgmstream": {"path": v} if v else None,
            "converter": {"path": c[-1], "source": src, "pin": spine.PIN} if c else None}


def fetch_converter(consent, app_dir, opener=urllib.request.urlopen):
    """Download the pinned upstream release into <app_dir>/tools, keeping it only if the checksum matches."""
    if not consent:
        raise ConsentRequired(spine.NOTICE)
    d = Path(app_dir) / "tools"
    d.mkdir(parents=True, exist_ok=True)
    dst, tmp = d / "SpineSkeletonDataConverter.exe", d / "SpineSkeletonDataConverter.exe.part"
    h = hashlib.sha256()
    try:
        with opener(spine.RELEASE) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                h.update(chunk); f.write(chunk)
        if h.hexdigest() != spine.RELEASE_SHA256:
            raise ChecksumMismatch(f"The download doesn't match the pinned {spine.PIN} release (sha256 {h.hexdigest()[:12]}…).")
        tmp.replace(dst)
        return dst
    finally:
        tmp.unlink(missing_ok=True)
