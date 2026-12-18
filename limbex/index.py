"""One pass over the download cache: every Sprite/Texture2D/TextAsset/AnimationClip/GameObject with its container path,
plus which bundle holds which internal file (cab). Saved under <out>/.index and reused until the cache changes."""
import json
import os
from multiprocessing import Pool
from pathlib import Path

from . import unity
from .backend.lifetime import worker_init

VERSION = 3  # bump when what _scan records changes: the catalog rescans everything once
KEEP = {"Sprite", "Texture2D", "TextAsset", "AnimationClip", "GameObject", "SpriteAtlas", "Font"}


def _scan(path, lazy=True):
    """-> (asset rows, [(cab, path)] this bundle provides, [(path, cab)] it references). lazy: decompress only the
    serialized files (bundlehead); a bundle it doesn't support is loaded whole."""
    from . import bundlehead
    rows, cabs, deps = [], [], set()
    try:
        try:
            env = bundlehead.load(path) if lazy else unity.load(path)
        except bundlehead.Unsupported:
            env = unity.load(path)
        files = getattr(env.file, "files", {})
        cabs = [k.lower() for k in files if isinstance(k, str) and not k.lower().endswith((".ress", ".resource"))]
        for f in files.values():
            for e in getattr(f, "externals", None) or []:
                deps.add(os.path.basename(getattr(e, "path", "") or "").lower())
        cont = {o.path_id: p for p, o in env.container.items()}
        for o in env.objects:
            if o.type.name in KEEP:
                try:
                    n = o.peek_name() or ""
                except Exception:
                    n = ""
                rows.append((path, o.path_id, o.type.name, n, cont.get(o.path_id, "")))
    except Exception as e:
        rows.append((path, 0, "ERROR", f"{type(e).__name__}: {e}", ""))
    finally:
        env = None
        unity.release_memory()
    return rows, [(c, path) for c in cabs], [(path, d) for d in sorted(deps - {""} - set(cabs))]


def _signature(files):
    st = [os.stat(f) for f in files]
    return f"{len(files)}:{sum(s.st_size for s in st)}:{max((s.st_mtime_ns for s in st), default=0)}"


def build(cache_dir, out_dir, unity_version, procs, log=print):
    """-> (rows, cab_map). rows: list of (bundle, path_id, type, name, container)."""
    files = sorted(str(p) for p in Path(cache_dir).glob("*/*/__data"))
    sig, d = _signature(files), Path(out_dir) / ".index"
    if (d / "signature").is_file() and (d / "signature").read_text() == sig:
        rows = [l.rstrip("\n").split("\t") for l in open(d / "assets.tsv", encoding="utf-8")]
        rows = [(r[0], int(r[1]), r[2], r[3], r[4]) for r in rows if len(r) == 5]
        return rows, json.loads((d / "cabs.json").read_text())
    log(f"Indexing {len(files)} game bundles (first run only, a few minutes)...")
    d.mkdir(parents=True, exist_ok=True)
    rows, cab_map, done = [], {}, 0
    with Pool(procs, initializer=worker_init, initargs=(unity.use_cab_map, ({}, unity_version))) as p:
        for r, c, _ in p.imap_unordered(_scan, files, chunksize=8):
            rows += r; cab_map.update(dict(c)); done += 1
            if done % 200 == 0:
                log(f"  {done}/{len(files)}")
    with open(d / "assets.tsv", "w", encoding="utf-8") as f:
        for r in rows:
            f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in r) + "\n")
    (d / "cabs.json").write_text(json.dumps(cab_map))
    (d / "signature").write_text(sig)
    errors = sum(r[2] == "ERROR" for r in rows)
    log(f"Indexed {len(rows)} assets" + (f" ({errors} bundles could not be read)" if errors else ""))
    return rows, cab_map
