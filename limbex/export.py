"""Export a selection of entities (any mix of kinds) with options: work happens in <out>/.limbex-partial-<job>,
then files are placed (folder) or packed (zip / tar.gz) with a collision policy. Nothing half-done is left behind on
cancel or failure, and a manifest records where every file came from."""
import json
import os
import shutil
import tarfile
import time
import unicodedata
import zipfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import __version__, kinds

LAYOUTS = ("sinner", "kind", "flat")


class Cancelled(Exception):
    pass



def _info(cat, kind, key):
    """A kind's extra manifest fields for an item (members, references, encounters...), if it has any."""
    mod = kinds.get(kind)
    e = kinds.load(cat, kind, key) if hasattr(mod, "manifest_info") else None
    return mod.manifest_info(cat, e) if e else {}


@dataclass
class Options:
    container: str = "folder"        # folder | zip | targz
    merged: bool = True              # one archive, or one per top-level folder
    layout: str = "sinner"           # sinner: Ishmael/10813_Hanafuda/poses ; kind: Identities/Ishmael/... ; flat: 10813_Hanafuda/poses
    png: str = "fast"                # fast | balanced | small (all lossless)
    formats: str = "original"        # original | converted | both
    spine_version: str = "4.2.11"
    keep_json: bool = True
    shared_deps: bool = True         # Spine atlas pages that live in other bundles
    extras: bool = False
    collisions: str = "rename"       # rename | overwrite | skip
    manifest: bool = True
    contents: dict = field(default_factory=dict)  # {kind: [content group names]}; missing = the kind's defaults
    animation: dict = field(default_factory=dict)  # {"fps": 30, "scale": 1.0}; per item, selection "anim" picks what

    @classmethod
    def from_dict(cls, d):
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in names})


def ascii_name(s):
    """Folder-safe ASCII: Ryōshū -> Ryoshu, Don Quixote -> DonQuixote."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return "".join(c for c in s if c.isalnum() or c in "-_")


def _free(p):
    """'a.png' -> 'a (2).png' -> 'a (3).png' ... first that doesn't exist."""
    if not p.exists():
        return p
    stem, suf = p.name, ""
    for ext in (".tar.gz",) + ((p.suffix,) if p.suffix else ()):
        if p.name.endswith(ext):
            stem, suf = p.name[:-len(ext)], ext
            break
    n = 2
    while (p.parent / f"{stem} ({n}){suf}").exists():
        n += 1
    return p.parent / f"{stem} ({n}){suf}"


def place(staging, out, policy):
    """Move every file from staging into out, keeping relative paths."""
    staging, out = Path(staging), Path(out)
    written = skipped = 0
    for src in sorted(p for p in staging.rglob("*") if p.is_file()):
        dst = out / src.relative_to(staging)
        if dst.exists():
            if policy == "skip":
                skipped += 1; src.unlink(); continue
            if policy == "rename":
                dst = _free(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst)); written += 1
    return {"written": written, "skipped": skipped}


def package(staging, out, container, name, policy):
    """Pack staging into out/<name>.zip or .tar.gz -> archive path. Archive names follow the collision policy too."""
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    dst = out / (name + (".zip" if container == "zip" else ".tar.gz"))
    if dst.exists() and policy != "overwrite":
        if policy == "skip":
            return None
        dst = _free(dst)
    tmp = dst.with_name(dst.name + ".part")
    files = sorted(p for p in Path(staging).rglob("*") if p.is_file())
    if container == "zip":
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:  # PNGs are already compressed
            for f in files:
                z.write(f, f.relative_to(staging).as_posix())
    else:
        with tarfile.open(tmp, "w:gz", compresslevel=1) as t:
            for f in files:
                t.add(f, f.relative_to(staging).as_posix())
    os.replace(tmp, dst)
    return str(dst)


def _stale(cat, bundle):
    try:
        st = os.stat(bundle)
    except OSError:
        return True
    sig = cat.bundle_sig(bundle)
    return sig is not None and sig != f"{st.st_size}:{st.st_mtime_ns}"  # files outside the index (sound banks) aren't bundles


def _rel(rec, staging):
    """Manifest record with paths relative to the export (sources too: derived files name what they came from)."""
    r = lambda p: Path(os.path.relpath(p, staging)).as_posix()  # noqa: E731
    out = dict(rec, path=r(rec["path"]))
    if rec.get("sources"):
        out["sources"] = [r(x) for x in rec["sources"]]
    return out


def expand(cat, selection, o):
    """The selection plus what its entries reference when their kind says so (an encounter: its battle map; with
    "Enemies (complete)", its units' Enemies entries). Each entry once, however many selected entries share it, written
    in its own category's folder."""
    out, seen = [], set()

    def add(it):
        k = (it["kind"], it["key"])
        if k not in seen:
            seen.add(k); out.append(it)
    for it in selection:
        add(it)
        mod = kinds.get(it["kind"])
        if hasattr(mod, "expand"):
            e = kinds.load(cat, it["kind"], it["key"])
            want = o.contents.get(it["kind"], [c[0] for c in mod.CONTENTS if c[2]])
            for kind, key in (mod.expand(cat, e, want) if e else []):
                add({"kind": kind, "key": key})
    return out


def plan(cat, selection, options):
    """What an export would do, before writing anything."""
    o = options if isinstance(options, Options) else Options.from_dict(options)
    selection = expand(cat, selection, o)
    units, missing, bundles = 0, [], {}
    for it in selection:
        e = kinds.load(cat, it["kind"], it["key"])
        jobs = kinds.get(it["kind"]).plan(cat, e, o) if e else []
        if not jobs:
            missing.append(it)
        units += len(jobs)
        bundles.update({j.bundle: j.bundle_bytes for j in jobs})
    return {"items": len(selection), "units": units, "bundles": len(bundles), "bundle_bytes": sum(bundles.values()),
            "needs_converter": o.formats != "original", "missing": missing, "animations": _anim_summary(cat, selection, o)}


def _anim_summary(cat, selection, o):
    """Animations and frames an export will write, from previews already built (others counted as unmeasured)."""
    from . import preview, render
    tot = {"animations": 0, "frames": 0, "seconds": 0.0, "unmeasured": 0}
    fps = int((o.animation or {}).get("fps", 30))
    for it in selection:
        mod = kinds.get(it["kind"])
        if "animations" not in o.contents.get(it["kind"], [c[0] for c in getattr(mod, "CONTENTS", ()) if c[2]]):
            continue
        clips = preview.cached_anim(cat, it["kind"], it["key"])
        if clips is None:
            tot["unmeasured"] += 1
            continue
        for k, v in render.summary(clips, it.get("anim"), fps).items():
            tot[k] += v
    tot["seconds"] = round(tot["seconds"], 2)
    return tot


def run(cat, selection, options, out_dir, sched, progress, cancelled, job_id, converter=None):
    o = options if isinstance(options, Options) else Options.from_dict(options)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    staging = out / f".limbex-partial-{job_id}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    try:
        jobs, owner, failed = [], {}, []
        selection = expand(cat, selection, o)
        for i, it in enumerate(selection):
            if cancelled():
                raise Cancelled()
            progress and progress("plan", i, len(selection))
            mod, e = kinds.get(it["kind"]), kinds.load(cat, it["kind"], it["key"])
            if not e:
                failed.append(dict(it, code="not_found", message="Not in the catalog any more; rescan.")); continue
            base = staging / mod.folder(e, o)
            planned = mod.plan(cat, e, o)
            if not planned:
                failed.append(dict(it, code="nothing_to_export", message="limbex found nothing to export for this one."))
            for j in planned:
                if j.bundle and _stale(cat, j.bundle):  # jobs that read no bundle (written data) can't be stale
                    failed.append(dict(it, code="stale_bundle", message="The game updated since the last scan; rescan and try again."))
                    continue
                want = o.contents.get(it["kind"], [c[0] for c in mod.CONTENTS if c[2]])
                want = mod.want_for(e, want) if hasattr(mod, "want_for") else want  # an entry exported through another kind
                j.args.update(out=str(base), **({"want": want} if "want" in j.args else {}),
                              **({"png": o.png} if "png" in j.args else {}),
                              **({"anim": dict(o.animation or {}, **(it.get("anim") or {}))} if "anim" in j.args else {}))
                jobs.append(j); owner[id(j)] = it
        progress and progress("export", 0, len(jobs))
        res = sched.run(jobs, progress and (lambda d, t: progress("export", d, t)), cancelled)
        if cancelled():
            raise Cancelled()
        records = {}
        for r in res:
            it = owner[id(r.job)]
            if not r.ok:
                failed.append(dict(it, code="unit_failed", message=r.error)); continue
            records.setdefault((it["kind"], it["key"]), []).extend(r.value.get("files", []))
            failed += [dict(it, code="asset_failed", message=f"{a['name']}: {a['error']}", asset=a)
                       for a in (r.value.get("counts") or {}).get("failures", [])]
        for it in selection:  # post passes per kind (Spine atlas pages, conversion)
            mod = kinds.get(it["kind"])
            if hasattr(mod, "finish") and (it["kind"], it["key"]) in records:
                e = kinds.load(cat, it["kind"], it["key"])
                rs = records[(it["kind"], it["key"])]
                for r in mod.finish(cat, e, staging / mod.folder(e, o), o, converter, records=rs):
                    if "problem" not in r:
                        rs.append(r); continue
                    pb = r["problem"]  # a skeleton a runtime would refuse: say so instead of looking successful
                    what = (["no atlas of its name"] if pb.get("no_atlas") else []) + \
                        ([f"atlas lacks {', '.join(pb['missing'][:5])}"] if pb.get("missing") and not pb.get("no_atlas") else []) + \
                        ([f"missing page {', '.join(pb['missing_pages'])}"] if pb.get("missing_pages") else [])
                    failed.append(dict(it, code="spine_incomplete", message=f"{pb['skeleton']}: {'; '.join(what)}", problem=pb))
            if cancelled():
                raise Cancelled()
        if o.manifest:
            man = {"engine": __version__, "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "options": asdict(o),
                   "items": [dict({"kind": k, "key": key, "files": [_rel(f, staging) for f in fs if Path(f["path"]).exists()]}, **_info(cat, k, key))
                             for (k, key), fs in records.items()],
                   "failed": failed}
            (staging / "limbex-manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
        progress and progress("place", 0, 1)
        archive = None
        if o.container == "folder":
            n = place(staging, out, o.collisions)
        else:
            name = f"limbex-export-{time.strftime('%Y%m%d-%H%M%S')}"
            if o.merged:
                archive = [package(staging, out, o.container, name, o.collisions)]
            else:
                archive = [package(d, out, o.container, d.name, o.collisions) for d in sorted(staging.iterdir()) if d.is_dir()]
            n = {"written": sum(1 for p in staging.rglob("*") if p.is_file()), "skipped": 0}
        if o.manifest:
            n["written"] -= 1  # count exported assets, not our own manifest
        return dict(n, failed=failed, manifest=o.manifest, archive=archive, out=str(out))
    finally:
        shutil.rmtree(staging, ignore_errors=True)


CHILD_MB = 800  # the export child itself: catalog, plan, manifest, the Spine post-pass (like the backend's own baseline)


def run_in_child(cat_path, selection, options, out_dir, budget_mb, workers, converter, job_id, progress_file, cancel_file, unity_version,
                 auto=False):
    """Worker entry: a whole export in its own process (planning, the scheduled units, the Spine post-pass), so the
    backend's threads stay free for the window. Progress goes to progress_file; cancel_file appearing cancels."""
    import json as _json
    from . import unity
    from .backend.lifetime import worker_init
    from .catalog import Catalog
    from .backend.lifetime import lower_priority
    lower_priority()
    cat = Catalog(cat_path)
    last = [0.0]

    def progress(stage, done, total, note=""):
        import time as _t
        if stage != "export" or _t.time() - last[0] > 0.2 or done == total:
            last[0] = _t.time()
            tmp = progress_file + ".tmp"
            try:  # best effort: on Windows the backend reading the file at that moment makes the replace fail
                with open(tmp, "w", encoding="utf-8") as f:
                    _json.dump({"stage": stage, "done": done, "total": total, "note": note}, f)
                os.replace(tmp, progress_file)
            except OSError:
                pass
    from .backend import scheduler as _s
    sched = _s.Scheduler(workers, max(500, budget_mb - CHILD_MB), {}, initializer=worker_init, initargs=(unity.use_cab_map, (cat.cab_map(), unity_version)))
    if auto:  # an automatic budget follows what's available now, as the backend's did (other programs come and go)
        sched.refresh = lambda: sched.budget.retotal(_s.default_budget("auto") + sum(sched.budget.held.values()))
    sched.waiting = lambda need, have: progress("memory", 0, 0, "" if need is None else
                                                f"Waiting for memory: the next step needs about {need / 1000:.1f} GB and {have / 1000:.1f} GB is available.")
    return run(cat, selection, Options.from_dict(options), out_dir, sched, lambda st, d, t: progress(st, d, t),
               lambda: os.path.exists(cancel_file), job_id, converter)
