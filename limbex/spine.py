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
    try:  # the backend's stdin is its request pipe: never hand it to a child
        # runtime/ first on PATH: the Windows converter needs the VC++ runtime DLLs shipped there
        env = dict(os.environ, PATH=os.pathsep.join([os.path.dirname(sys.executable), os.environ.get("PATH", "")]))
        r = subprocess.run([*conv, str(src), str(dst), *extra], capture_output=True, stdin=subprocess.DEVNULL,
                           timeout=600, env=env)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 0


def _skins(d):
    s = d.get("skins") or []
    return s if isinstance(s, list) else [{"name": k, "attachments": v} for k, v in s.items()]


def shape(d):
    """What must survive the conversion: counts of bones/slots/constraints, non-empty skins, animation names."""
    named = sorted((s["name"], len(s.get("attachments", {}))) for s in _skins(d) if s.get("attachments"))
    return [len(d.get(k) or []) for k in ("bones", "slots", "ik", "transform", "path")], named, sorted(d.get("animations", {}))


def prepare(d):
    """Game JSON -> what the converter gets, so the 4.2 runtime poses it like the game's 4.0 runtime:
    - the default skin first and never empty: spine-cpp 4.2 drops an empty default skin but the converter counts it
      in linked-mesh/deform skin indices, which then point one skin too far (crash or missing meshes).
    - world transform constraints: 4.0 ignores negative scale mixes, 4.2 applies them; clamp them to 0."""
    skins = _skins(d)
    default = [s for s in skins if s.get("name") == "default"]
    rest = [s for s in skins if s.get("name") != "default"]
    first = default[0] if default else {"name": "default", "attachments": {}}
    if not first.get("attachments"):
        slot = next(iter(d.get("slots") or []), None)
        if slot:  # an inert point nothing names: keeps the skin, draws nothing
            first["attachments"] = {slot["name"]: {"__limbex_keep_default": {"type": "point"}}}
    d["skins"] = [first] + rest
    world = {c["name"] for c in d.get("transform") or [] if not c.get("local") and not c.get("relative")}
    keys = [c for c in d.get("transform") or [] if c["name"] in world]
    for a in (d.get("animations") or {}).values():
        keys += [k for n, ks in (a.get("transform") or {}).items() if n in world for k in ks]
    for k in keys:
        if "mixScaleX" in k:
            k.setdefault("mixScaleY", k["mixScaleX"])
        for m in ("mixScaleX", "mixScaleY"):
            if k.get(m, 0) < 0:
                k[m] = 0
    return d


def convert_tree(conv, root, version=VERSION):
    """Every Spine skeleton .json under root -> .skel beside it, read back to check. -> (ok, prepared, failed).
    The converter only sees ASCII temp names (it takes narrow paths: non-ASCII folders fail on Windows)."""
    ok = changed = bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        src, out, back = (os.path.join(tmp, n) for n in ("in.json", "out.skel", "back.json"))
        for dp, _, fs in os.walk(root):
            if os.path.basename(dp) != "spine" and not (os.path.basename(dp) == "layers" and os.path.basename(os.path.dirname(dp)) == "spine"):
                continue
            for f in fs:
                if not f.endswith(".json"):
                    continue
                try:
                    d = json.load(open(os.path.join(dp, f), encoding="utf-8-sig"))
                except ValueError:
                    continue
                if not isinstance(d, dict) or "skeleton" not in d:
                    continue
                before = json.dumps(d, sort_keys=True)
                d = prepare(d)
                changed += json.dumps(d, sort_keys=True) != before
                json.dump(d, open(src, "w", encoding="utf-8"), ensure_ascii=False)
                dst = os.path.join(dp, f[:-5] + ".skel")
                if _run(conv, src, out, "-v", version) and _run(conv, out, back):
                    b = json.load(open(back, encoding="utf-8"))
                    if b.get("skeleton", {}).get("spine") == version and shape(b) == shape(d):
                        shutil.move(out, dst)
                        ok += 1
                        continue
                bad += 1
                if os.path.exists(dst):
                    os.remove(dst)
    return ok, changed, bad


def _atlas(text):
    """-> (pages, regions): unindented lines without a colon; a page line names an image."""
    names = [l.strip() for l in text.splitlines() if l.strip() and ":" not in l and not l[0].isspace()]
    return {n for n in names if n.lower().endswith((".png", ".jpg"))}, {n for n in names if not n.lower().endswith((".png", ".jpg"))}


def check(root):
    """Every skeleton .json in a spine/ folder under root against the atlas of its name, the way a runtime's atlas
    attachment loader resolves it: region/mesh/linkedmesh path (or name) in any skin -> atlas region; atlas pages ->
    files beside it. -> [{"skeleton", "missing", "missing_pages", "no_atlas"}] for the incomplete ones."""
    out = []
    for dp, _, fs in os.walk(root):
        if "spine" not in Path(dp).parts:
            continue
        for f in sorted(fs):
            if not f.endswith(".json"):
                continue
            try:
                d = json.load(open(os.path.join(dp, f), encoding="utf-8-sig"))
            except ValueError:
                continue
            if not isinstance(d, dict) or "skeleton" not in d:
                continue
            need = {a.get("path") or a.get("name") or n for s in _skins(d) for atts in (s.get("attachments") or {}).values()
                    for n, a in atts.items() if a.get("type", "region") in ("region", "mesh", "linkedmesh")}
            atlas = os.path.join(dp, f[:-5] + ".atlas")
            pages, regions = _atlas(open(atlas, encoding="utf-8-sig").read()) if os.path.exists(atlas) else (set(), set())
            p = {"skeleton": os.path.relpath(os.path.join(dp, f), root), "missing": sorted(need - regions),
                 "missing_pages": sorted(pg for pg in pages if not os.path.exists(os.path.join(dp, pg))), "no_atlas": not os.path.exists(atlas)}
            if p["missing"] and not p["no_atlas"] or p["missing_pages"] or p["no_atlas"] and need:
                out.append(p)
    return out
