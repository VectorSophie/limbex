"""Enemy catalogue and export audit: every entry's preview and export plan, a real export of every entry (battle sprites,
particle data, companions), and rendered animations for the representative bosses plus a sample. Writes a JSON report
and prints a summary; the exported files stay in <out> for inspection.

    python tools/audit_enemies.py <game folder> <catalog.sqlite> <out folder> [sample size]
"""
import json
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
REPRESENTATIVE = ["8390_RealDon_1pAppearance", "8049_DongLang_1pAppearance", "8105_AhabAppearance", "8106_Ahab_AwakenAppearance",
                  "8029_CromerAppearance", "1347_Index_fatherAppearance", "1322_Pinky_FatherAppearance", "1314_Thumb_FatherAppearance",
                  "1327_MiddleFinger_fatherAppearance", "1331_RingFinger_FatherAppearance", "1485_WarderAppearance",
                  "1223_KnightOfDespairAppearance", "8024_Nothing_ThereAppearance", "10204_Shadow", "8041_BrassBullAppearance",
                  "1411_WaterFishAppearance", "8008_Maggotapple_p1Appearance", "8608_ElcSheep_AbnormalityAppearance",
                  "8629_TiedKingAppearance", "8109_WalkingPearlAppearance"]


def main(game, catalog_path, out, sample=40):
    from limbex import catalog, export, kinds, paths, preview, unity
    from limbex.backend import scheduler
    from limbex.backend.lifetime import worker_init
    unity.set_unity_version(paths.game_data(game))
    cat = catalog.Catalog(catalog_path)
    unity.use_cab_map(cat.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    keys = [e["key"] for e in cat.query("enemy", {})]
    mod, report, t0 = kinds.get("enemy"), {"entries": len(keys), "preview": {}, "plan": {}, "export": {}, "animations": {}}, time.time()
    for k in keys:  # preview and plan for every entry
        e = kinds.load(cat, "enemy", k)
        try:
            r = preview.anim(cat, "enemy", k, str(out / "previews"))
            report["preview"][k] = {"clips": len(r["clips"]), "actions": len({c["action"] for c in r["clips"] if c.get("action")}),
                                    "frame_objects": any(c.get("motion") == "frame_objects" for c in r["clips"]),
                                    "states": any(p["name"] == "state" for c in r["clips"] for p in c.get("params", [])),
                                    "unpreviewable": r.get("unpreviewable", []), "parts": bool(r.get("parts"))}
        except Exception as ex:  # noqa: BLE001 - an audit records failures instead of stopping
            report["preview"][k] = {"error": f"{type(ex).__name__}: {ex}"}
        report["plan"][k] = len(mod.plan(cat, e, export.Options(contents={"enemy": ["sprites", "particles", "companions"]})))
    s = scheduler.Scheduler(min(16, os.cpu_count() or 2), scheduler.default_budget(), {}, initializer=worker_init,
                            initargs=(unity.use_cab_map, (cat.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))

    def run(sel, dst, contents):
        return export.run(cat, [{"kind": "enemy", "key": k} for k in sel], export.Options(contents={"enemy": contents}),
                          dst, s, None, lambda: False, "audit", None)
    r = run(keys, out / "all", ["sprites", "particles", "companions"])
    man = json.loads((out / "all" / "limbex-manifest.json").read_text(encoding="utf-8"))
    files = {it["key"]: it["files"] for it in man["items"]}
    missing = [f["path"] for fs in files.values() for f in fs if not (out / "all" / f["path"]).exists()]
    report["export"] = {"written": r.get("written"), "failed": Counter(f["code"] for f in man["failed"]),
                        "failures": man["failed"][:200], "entries_without_files": sorted(set(keys) - set(files)),
                        "manifest_paths_missing": missing[:50]}
    rng = random.Random(19)
    picked = [k for k in REPRESENTATIVE if k in keys] + rng.sample([k for k in keys if k not in REPRESENTATIVE], min(sample, len(keys)))
    r = run(picked, out / "anim", ["animations"])
    man = json.loads((out / "anim" / "limbex-manifest.json").read_text(encoding="utf-8"))
    report["animations"] = {"entries": len(picked), "written": r.get("written"), "failed": Counter(f["code"] for f in man["failed"]),
                            "failures": man["failed"][:100],
                            "without_frames": sorted(k for k in picked if not any("/animations/" in f["path"] for it in man["items"] if it["key"] == k for f in it["files"])
                                                     and report["preview"].get(k, {}).get("clips"))}
    report["seconds"] = round(time.time() - t0)
    (out / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=dict), encoding="utf-8")
    p = report["preview"]
    print(f"{len(keys)} entries in {report['seconds']} s")
    ok = [v for v in p.values() if "error" not in v]
    print(f"preview: {sum('error' in v for v in p.values())} errors")
    print(f"animation coverage (separate from sprite extraction): {sum(1 for v in ok if v.get('actions'))} of {len(keys)} entries have "
          f"playable actions; {sum(1 for v in ok if v.get('clips'))} have any clip; frame-object motions in "
          f"{sum(1 for v in ok if v.get('frame_objects'))}, part states in {sum(1 for v in ok if v.get('states'))}; no clip: "
          f"{sorted(k for k, v in p.items() if not v.get('clips'))}; forms not previewed: "
          f"{ {k: v['unpreviewable'] for k, v in p.items() if v.get('unpreviewable')} }")
    print(f"plan: {sum(1 for v in report['plan'].values() if not v)} entries plan nothing")
    ex = report["export"]
    print(f"export: {ex['written']} files, failed {dict(ex['failed'])}, {len(ex['entries_without_files'])} entries without files, "
          f"{len(ex['manifest_paths_missing'])} manifest paths missing")
    an = report["animations"]
    print(f"animations ({an['entries']} entries): {an['written']} files, failed {dict(an['failed'])}, "
          f"{len(an['without_frames'])} previewable entries without frames")


if __name__ == "__main__":
    main(*sys.argv[1:4], *(int(a) for a in sys.argv[4:5]))
