"""Incremental update benchmark on real data, without touching it: shadow trees of symlinks mirror the download cache and
the install; a scenario "changes" files by replacing a symlink with a copy (a new mtime), removes or adds bundles; a
copy of the catalog, its paths rewritten to the shadows, is updated. Reports per scenario: bundles re-read, the scan and
rebuild times, which kinds rebuilt, and how many cached previews survived.

  python tools/bench_update.py --catalog CAT --game GAME --cache CACHE --work DIR [--out results.json]
(Linux / macOS: needs symlinks.)
"""
import argparse
import json
import os
import random
import shutil
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def shadow(src, dst):
    for dp, dn, fn in os.walk(src):
        rel = os.path.relpath(dp, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in fn:
            os.symlink(os.path.join(dp, f), os.path.join(dst, rel, f))


def materialize(p):
    """A symlink becomes a real copy with a newer mtime: the scanner sees a changed file."""
    real = os.path.realpath(p)
    os.remove(p); shutil.copy2(real, p)
    st = os.stat(p); os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))


def main():
    from limbex import catalog, paths, unity
    from limbex.backend.lifetime import worker_init  # noqa: F401
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    w = Path(a.work); shutil.rmtree(w, ignore_errors=True); w.mkdir(parents=True)
    sc, sg = w / "cache", w / "game"
    shadow(a.cache, sc); shadow(a.game, sg)
    db = w / "catalog.sqlite"
    for suf in ("", "-wal", "-shm"):
        if os.path.exists(a.catalog + suf):
            shutil.copy2(a.catalog + suf, str(db) + suf)
    con = sqlite3.connect(db)  # point the copy at the shadows (paths are stored absolute)
    for t, cols in {"asset": ["bundle"], "bundle": ["path"], "cab": ["bundle"], "dep": ["bundle"], "preview": ["file", "bundles"],
                    "entity": ["data"], "meta": ["v"]}.items():
        for c in cols:
            con.execute(f"UPDATE {t} SET {c} = replace(replace({c}, ?, ?), ?, ?)", (a.cache, str(sc), a.game, str(sg)))
    con.commit(); con.close()
    unity.set_unity_version(paths.game_data(str(sg)))
    cat = catalog.Catalog(db)
    unity.use_cab_map(cat.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)
    t = time.time(); print("bring the copy current:", catalog.rebuild_entities(cat, str(sg)), f"{time.time() - t:.1f}s")

    def bundle_of(container_glob, type="TextAsset"):
        r = cat.select(type=type, container_glob=container_glob)
        return r[0][0] if r else None
    loc = paths.localize_dir(str(sg)) / "en"
    scenarios = [
        ("static data (battle-story)", lambda: materialize(bundle_of("*/static-data/battle-story/*"))),
        ("one identity's art bundle", lambda: materialize(next(r[0] for r in cat.select(type="Sprite", name_glob="10813_*")))),
        ("a localization file (EN Enemies)", lambda: (materialize(str(next(loc.glob("EN_Enemies*.json")))),
                                                     open(next(loc.glob("EN_Enemies*.json")), "a").write("\n"))),
        ("a story dialogue file", lambda: (materialize(str(loc / "StoryData" / "EN_S602B.json")),
                                          open(loc / "StoryData" / "EN_S602B.json", "a").write("\n"))),
        ("a bundle removed (a background)", lambda: os.remove(next(r[0] for r in cat.select(type="GameObject", name_glob="BattleMapPreset_*")))),
        ("a bundle added (a copy of an enemy's)", lambda: (os.makedirs(sc / "zz_added" / "v", exist_ok=True),
                                                           shutil.copy2(os.path.realpath(next(r[0] for r in cat.select(type="GameObject", name_glob="8390_*"))),
                                                                        sc / "zz_added" / "v" / "__data"))),
        ("50 random bundles", lambda: [materialize(p) for p in random.Random(7).sample(sorted({r[0] for r in cat.select(type="Sprite")}), 50)]),
    ]
    res = []
    from concurrent.futures import ProcessPoolExecutor  # noqa: F401
    for name, change in scenarios:
        previews = cat.db.execute("SELECT count(*) FROM preview").fetchone()[0]
        change()
        t0 = time.time(); r = cat.scan(sc, str(sg), procs=8, unity_version=unity.UnityPy.config.FALLBACK_UNITY_VERSION); t1 = time.time()
        unity.use_cab_map(cat.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)
        rebuilt = catalog.rebuild_entities(cat, str(sg)); t2 = time.time()
        valid = sum(1 for k, key, what in cat.db.execute("SELECT kind, key, what FROM preview") if cat.preview_get(k, key, what))
        row = {"scenario": name, "bundles_reread": r["changed"], "scan_s": round(t1 - t0, 1), "rebuild_s": round(t2 - t1, 1),
               "rebuilt": [k for k in rebuilt if k != "_events"], "event_facets": "_events" in rebuilt,
               "previews_before": previews, "previews_still_valid": valid}
        print(json.dumps(row)); res.append(row)
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
