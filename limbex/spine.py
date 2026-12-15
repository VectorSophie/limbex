"""Spine 4.0 .json (what the game ships) -> binary Spine 4.2.11 .skel (what Slay the Spire 2 loads), checked by
reading every .skel back. Converter: wang606/SpineSkeletonDataConverter (PolyForm Noncommercial: personal use only)."""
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
RELEASE = "https://github.com/wang606/SpineSkeletonDataConverter/releases/latest/download/SpineSkeletonDataConverter.exe"


def find_converter():
    for p in (REPO / "tools" / "bin" / EXE, SUBMODULE / "build" / EXE, SUBMODULE / "build" / "Release" / EXE):
        if p.is_file():
            return p
    w = shutil.which(EXE)
    return Path(w) if w else None


def get_converter(ask, log=print):
    """Find it; else build it from the submodule (needs cmake + a C++20 compiler) or, on Windows, download the
    author's release .exe. Asks first. -> path or None (the .skel step is then skipped)."""
    c = find_converter()
    if c:
        return c
    if sys.platform == "win32":
        if not ask(f"The Spine converter is needed to make .skel files. Download it from its author's GitHub release?\n  {RELEASE}"):
            return None
        dst = REPO / "tools" / "bin" / EXE
        dst.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(RELEASE, dst)
        return dst
    if not (SUBMODULE / "CMakeLists.txt").is_file():
        log("Spine converter missing: run  git submodule update --init  in the limbex folder, then try again.")
        return None
    if not shutil.which("cmake"):
        log("Spine converter needs cmake and a C++ compiler to build (e.g. sudo apt install cmake g++).")
        return None
    if not ask("Build the Spine converter from tools/SpineSkeletonDataConverter now? (about a minute)"):
        return None
    b = SUBMODULE / "build"
    subprocess.run(["cmake", "-S", str(SUBMODULE), "-B", str(b), "-DCMAKE_BUILD_TYPE=Release"], check=True)
    subprocess.run(["cmake", "--build", str(b), "--config", "Release", "-j", str(os.cpu_count() or 4)], check=True)
    return find_converter()


def _run(conv, src, dst, *extra):
    if os.path.exists(dst):
        os.remove(dst)
    subprocess.run([str(conv), str(src), str(dst), *extra], capture_output=True)
    return os.path.exists(dst) and os.path.getsize(dst) > 0


def shape(d):
    """What must survive the conversion: counts of bones/slots/constraints, non-empty skins, animation names."""
    skins = d.get("skins") or []
    skins = skins if isinstance(skins, list) else [{"name": k, "attachments": v} for k, v in skins.items()]
    named = sorted((s["name"], len(s.get("attachments", {}))) for s in skins if s.get("attachments"))
    return [len(d.get(k) or []) for k in ("bones", "slots", "ik", "transform", "path")], named, sorted(d.get("animations", {}))


def convert_tree(conv, root):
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
                    if _run(conv, src, dst, "-v", VERSION) and _run(conv, dst, back):
                        b = json.load(open(back, encoding="utf-8"))
                        if b.get("skeleton", {}).get("spine") == VERSION and shape(b) == shape(d):
                            ok += 1; fixed += attempt
                            break
                else:
                    bad += 1
                    if os.path.exists(dst):
                        os.remove(dst)
    return ok, fixed, bad
