"""Spine 4.0 .json (what the game ships) -> binary Spine 4.2.11 .skel (what Slay the Spire 2 loads), checked by
reading every .skel back. Converter: wang606/SpineSkeletonDataConverter (PolyForm Noncommercial: personal use only)."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

VERSION = "4.2.11"  # what existing StS2 mods ship
REPO = Path(__file__).resolve().parent.parent
SUBMODULE = REPO / "tools" / "SpineSkeletonDataConverter"
EXE = "SpineSkeletonDataConverter" + (".exe" if sys.platform == "win32" else "")
# pinned to the same upstream version as the tools/SpineSkeletonDataConverter submodule (tag v3.8 = 5ecb213)
PIN = "v3.8"
RELEASE = f"https://github.com/wang606/SpineSkeletonDataConverter/releases/download/{PIN}/SpineSkeletonDataConverter.exe"
RELEASE_SHA256 = "b2ca82e46f1f4ca463abf0ccfab32e3c01eb0dd89fc7289b6478f728ca8ed68a"  # GitHub's digest for that asset
NOTICE = ("SpineSkeletonDataConverter by wang606, PolyForm Noncommercial 1.0.0: free for personal, non-commercial use.\n"
          "limbex doesn't include it; this downloads the author's own release to your computer.")


def find_converter(manual=None):
    """-> argv prefix to run the converter ([exe] or ["wine", exe]), or None. `manual`: a path the user picked."""
    if manual and Path(manual).is_file():
        return ["wine", str(manual)] if str(manual).lower().endswith(".exe") and sys.platform != "win32" else [str(manual)]
    win_exe = REPO / "tools" / "bin" / "SpineSkeletonDataConverter.exe"
    for p in (REPO / "tools" / "bin" / EXE, SUBMODULE / "build" / EXE, SUBMODULE / "build" / "Release" / EXE):
        if p.is_file():
            return [str(p)]
    if sys.platform != "win32" and win_exe.is_file() and shutil.which("wine"):
        return ["wine", str(win_exe)]
    w = shutil.which(EXE)
    return [w] if w else None


def _download(log):
    dst = REPO / "tools" / "bin" / "SpineSkeletonDataConverter.exe"
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".part")
    urllib.request.urlretrieve(RELEASE, tmp)
    h = hashlib.sha256(tmp.read_bytes()).hexdigest()
    if h != RELEASE_SHA256:
        tmp.unlink()
        log(f"Downloaded converter doesn't match the pinned checksum (got {h[:12]}…); not using it.")
        return None
    tmp.replace(dst)
    return dst


def get_converter(ask, log=print):
    """Find it; else (Windows) download the pinned release .exe, or (Linux/macOS) build the submodule
    (cmake + C++ compiler), or as a last resort run the Windows .exe under Wine. Asks first.
    -> argv prefix or None (the .skel step is then skipped; original Spine .json is still exported)."""
    c = find_converter()
    if c:
        return c
    if sys.platform == "win32":
        if not ask(f"{NOTICE}\nDownload it ({PIN}, checksum-verified) from {RELEASE}?"):
            return None
        return [str(d)] if (d := _download(log)) else None
    if (SUBMODULE / "CMakeLists.txt").is_file() and shutil.which("cmake"):
        if not ask(f"{NOTICE}\nBuild it from tools/SpineSkeletonDataConverter ({PIN}) now? (about a minute)"):
            return None
        b = SUBMODULE / "build"
        subprocess.run(["cmake", "-S", str(SUBMODULE), "-B", str(b), "-DCMAKE_BUILD_TYPE=Release"], check=True)
        subprocess.run(["cmake", "--build", str(b), "--config", "Release", "-j", str(os.cpu_count() or 4)], check=True)
        return find_converter()
    if shutil.which("wine"):
        if ask(f"{NOTICE}\nNo compiler found. Download the Windows release ({PIN}, checksum-verified) and run it with Wine?"):
            return ["wine", str(d)] if (d := _download(log)) else None
        return None
    if not (SUBMODULE / "CMakeLists.txt").is_file():
        log("Spine converter missing: run  git submodule update --init  in the limbex folder, then try again.")
    else:
        log("Spine converter needs cmake and a C++ compiler to build (e.g. sudo apt install cmake g++), or Wine.")
    return None


def _run(conv, src, dst, *extra):
    if os.path.exists(dst):
        os.remove(dst)
    subprocess.run([*conv, str(src), str(dst), *extra], capture_output=True)
    return os.path.exists(dst) and os.path.getsize(dst) > 0


def shape(d):
    """What must survive the conversion: counts of bones/slots/constraints, non-empty skins, animation names."""
    skins = d.get("skins") or []
    skins = skins if isinstance(skins, list) else [{"name": k, "attachments": v} for k, v in skins.items()]
    named = sorted((s["name"], len(s.get("attachments", {}))) for s in skins if s.get("attachments"))
    return [len(d.get(k) or []) for k in ("bones", "slots", "ik", "transform", "path")], named, sorted(d.get("animations", {}))


def convert_tree(conv, root, version=VERSION):
    """Every Spine skeleton .json under root -> .skel beside it. -> (ok, needed_default_skin, failed)."""
    ok = fixed = bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        back = os.path.join(tmp, "back.json")
        for dp, _, fs in os.walk(root):
            for f in fs:
                src = os.path.join(dp, f)
                if not f.endswith(".json") or os.path.basename(dp) != "spine":
                    continue
                try:
                    d = json.load(open(src, encoding="utf-8-sig"))
                except ValueError:
                    continue
                if "skeleton" not in d:
                    continue
                dst = src[:-5] + ".skel"
                for attempt in (0, 1):
                    if attempt:  # the converter can't read skeletons with no default skin back: add an empty one
                        d["skins"].insert(0, {"name": "default", "attachments": {}})
                        src = os.path.join(tmp, "withdefault.json")
                        json.dump(d, open(src, "w", encoding="utf-8"), ensure_ascii=False)
                    if _run(conv, src, dst, "-v", version) and _run(conv, dst, back):
                        b = json.load(open(back, encoding="utf-8"))
                        if b.get("skeleton", {}).get("spine") == version and shape(b) == shape(d):
                            ok += 1; fixed += attempt
                            break
                else:
                    bad += 1
                    if os.path.exists(dst):
                        os.remove(dst)
    return ok, fixed, bad
