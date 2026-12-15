"""Portable limbex packages: Windows ZIP (official embeddable CPython) and Linux tarball (python-build-standalone).

  python packaging/build.py --target win64|linux64 --exe build/app/limbex[.exe] [--build-dir build/app] [--out dist]
  python packaging/build.py --lock      # re-resolve the wheel pins from PyPI (sha256 from PyPI's own digests)

Everything downloaded is pinned by sha256 in pins.json and cached in ~/.cache/limbex-build. Stdlib only. The build
refuses to finish if a forbidden file (game data, game fonts, FMOD) ends up in the package.
"""
import argparse
import fnmatch
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PINS = HERE / "pins.json"
CACHE = Path(os.environ.get("LIMBEX_BUILD_CACHE") or Path.home() / ".cache" / "limbex-build")
FORBIDDEN = ("*.bank", "*.bundle", "__data", "Mikodacs*", "SCDream*", "HigashiOme*", "fmod*.dll", "libfmod*", "*spine-*",
             "SpineSkeletonDataConverter*")
# UnityPy's own dependency list includes fmod_toolkit (FMOD binaries): wheels are pinned explicitly, without it
REQUIREMENTS = {"UnityPy": "1.25.4", "Pillow": "13.0.0", "lz4": "4.4.5", "brotli": "1.2.1", "texture2ddecoder": "1.0.6",
                "etcpak": "0.9.15", "astc-encoder-py": "0.1.12", "fsspec": "2026.9.0", "attrs": "26.1.0", "tpk_ar": "0.2.4", "archspec": "0.2.9"}
PLATFORM = {"win64": ("win_amd64",), "linux64": ("manylinux", "x86_64")}


def forbidden(root):
    return [str(p) for p in Path(root).rglob("*") if p.is_file() and any(fnmatch.fnmatch(p.name, f) for f in FORBIDDEN)]


def fetch(entry):
    """-> local path of a pinned download, verified."""
    CACHE.mkdir(parents=True, exist_ok=True)
    dst = CACHE / f"{entry['sha256'][:16]}-{entry['url'].rsplit('/', 1)[-1]}"
    if not dst.exists():
        print(f"  downloading {entry['url']}")
        tmp = dst.with_suffix(".part")
        with urllib.request.urlopen(entry["url"]) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        tmp.replace(dst)
    h = hashlib.sha256(dst.read_bytes()).hexdigest()
    if h != entry["sha256"]:
        dst.unlink()
        sys.exit(f"checksum mismatch for {entry['url']}: got {h}")
    return dst


def lock():
    pins = json.loads(PINS.read_text(encoding="utf-8"))
    pins["wheels"] = {}
    for target, tags in PLATFORM.items():
        out = []
        for project, ver in REQUIREMENTS.items():
            files = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{project}/{ver}/json"))["urls"]

            def score(f):
                n = f["filename"]
                if not n.endswith(".whl"):
                    return 1 if n.endswith(".tar.gz") else 0  # pure-Python sdist: package folder is copied as is
                if "none-any" in n:
                    return 3
                if all(t in n for t in tags) and ("cp312-cp312" in n or "abi3" in n) and "musllinux" not in n:
                    return 4
                return 0
            best = max(files, key=score)
            if not score(best):
                sys.exit(f"no usable file for {project} {ver} on {target}")
            out.append({"project": project, "name": best["filename"], "url": best["url"], "sha256": best["digests"]["sha256"]})
        pins["wheels"][target] = out
    PINS.write_text(json.dumps(pins, indent=1) + "\n", encoding="utf-8")
    print(f"locked {sum(map(len, pins['wheels'].values()))} files")


def install_wheels(pins, target, site):
    site.mkdir(parents=True, exist_ok=True)
    for w in pins["wheels"][target]:
        p = fetch(w)
        if p.name.endswith(".whl"):
            zipfile.ZipFile(p).extractall(site)
        else:  # pure-Python sdist: copy its package folder + licence
            with tarfile.open(p) as t:
                top = t.getnames()[0].split("/")[0]
                pkg = w["project"].replace("-", "_")
                for m in t.getmembers():
                    rel = m.name[len(top) + 1:]
                    if m.isfile() and (rel.startswith(pkg + "/") or rel == "LICENSE"):
                        dst = site / (rel if rel != "LICENSE" else f"{pkg}-LICENSE")
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        dst.write_bytes(t.extractfile(m).read())


def python_runtime(pins, target, dst):
    p = fetch(pins["python"][target])
    if target == "win64":
        zipfile.ZipFile(p).extractall(dst)
        pth = next(dst.glob("python3*._pth"))
        zipname = pth.name.replace("._pth", ".zip")
        # import site off: nothing from the user's machine leaks in; app/ and site-packages are explicit
        pth.write_text(f"{zipname}\n.\nLib\\site-packages\n..\\app\n", encoding="utf-8")
        return dst / "Lib" / "site-packages"
    with tarfile.open(p) as t:
        t.extractall(dst.parent / "_py", filter="data")
    shutil.move(str(dst.parent / "_py" / "python"), str(dst))
    shutil.rmtree(dst.parent / "_py")
    site = next(dst.glob("lib/python3.*/site-packages"))
    (site / "limbex-app.pth").write_text("../../../../app\n", encoding="utf-8")  # site-packages -> root/app
    return site


def vgmstream(pins, target, dst):
    dst.mkdir(parents=True, exist_ok=True)
    zipfile.ZipFile(fetch(pins["vgmstream"][target])).extractall(dst)
    for f in dst.iterdir():
        if f.name.startswith("vgmstream-cli"):
            f.chmod(0o755)


def build(target, exe, build_dir, out, dry):
    pins = json.loads(PINS.read_text(encoding="utf-8"))
    version = next(l.split('"')[1] for l in (ROOT / "pyproject.toml").read_text().splitlines() if l.startswith("version"))
    name = f"limbex-{version}-{target}"
    plan = [("limbex" + (".exe" if target == "win64" else ""), f"frontend {exe}"),
            ("assets/fallback/", "OFL Pretendard (from the frontend build)"),
            ("runtime/", f"CPython {pins['python'][target]['version']} ({pins['python'][target]['url'].rsplit('/', 1)[-1]})"),
            ("runtime/…/site-packages/", f"{len(pins['wheels'][target])} pinned wheels"),
            ("app/limbex/", "engine source"), ("tools/vgmstream/", pins["vgmstream"][target]["url"].rsplit("/", 1)[-1]),
            ("licenses/", "third-party licence texts"), ("THIRD_PARTY_NOTICES.md", ""), ("README.txt", "")]
    print(f"{name}:")
    for p, what in plan:
        print(f"  {p:28} {what}")
    if dry:
        return None
    stage = Path(out) / name
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    shutil.copy2(exe, stage / plan[0][0])
    fb = Path(exe).parent / "assets"
    if fb.is_dir():
        shutil.copytree(fb, stage / "assets")
    site = python_runtime(pins, target, stage / "runtime")
    install_wheels(pins, target, site)
    shutil.copytree(ROOT / "limbex", stage / "app" / "limbex", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    vgmstream(pins, target, stage / "tools" / "vgmstream")
    lic = stage / "licenses"
    lic.mkdir()
    cache = dict(l.split("=", 1) for l in (Path(build_dir) / "CMakeCache.txt").read_text().splitlines() if "=" in l and not l.startswith(("#", "//")))
    for name, dst in (("raylib", "raylib-LICENSE.txt"), ("cjson", "cJSON-LICENSE.txt")):
        src = Path(cache.get(f"{name}_SOURCE_DIR:STATIC") or Path(build_dir) / "_deps" / f"{name}-src")
        src = next(p for p in (src / "LICENSE", src.parent / "LICENSE") if p.is_file())  # raylib's SOURCE_DIR is its src/
        shutil.copy2(src, lic / dst)
    shutil.copy2(HERE / "THIRD_PARTY_NOTICES.md", stage)
    shutil.copy2(HERE / "README.txt", stage)
    bad = forbidden(stage)
    if bad:
        shutil.rmtree(stage)
        sys.exit("refusing to package forbidden files:\n  " + "\n  ".join(bad))
    if target == "win64":
        archive = shutil.make_archive(str(stage), "zip", stage.parent, stage.name)
    else:
        archive = str(stage) + ".tar.gz"
        with tarfile.open(archive, "w:gz") as t:
            t.add(stage, stage.name)
    print(f"-> {archive} ({os.path.getsize(archive) / 1e6:.0f} MB); unpacked in {stage}")
    return archive


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=("win64", "linux64"))
    ap.add_argument("--exe")
    ap.add_argument("--build-dir", default=str(ROOT / "build" / "app"))
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--lock", action="store_true")
    a = ap.parse_args()
    if a.lock:
        return lock()
    if not a.target or not a.exe:
        ap.error("--target and --exe are required")
    build(a.target, a.exe, a.build_dir, a.out, a.dry_run)


if __name__ == "__main__":
    main()
