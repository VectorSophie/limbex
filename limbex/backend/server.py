"""Protocol v1 server: request -> reply (same id), plus events. Handlers run on a small thread pool; heavy work runs
in jobs (jobs.py). Nothing but protocol JSON is ever written to stdout; logs go to <app_dir>/backend.log."""
import json
import logging
import os
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import PROTOCOL
from .jobs import Failure, JobManager
from .. import __version__ as ENGINE

METHODS = {}
DEBUG = {}


def method(name, debug=False):
    def deco(fn):
        (DEBUG if debug else METHODS)[name] = fn
        return fn
    return deco


DEFAULT_CONFIG = {"lang": "en", "png": "fast", "workers": "auto", "memory_mb": "auto", "output_dir": None,
                  "game_dir": None, "cache_dir": None, "export": {}, "preview_cache_mb": 2048}
BUILTIN_PRESETS = [{"name": "Slay the Spire 2", "builtin": True,
                    "options": {"formats": "both", "spine_version": "4.2.11", "layout": "sinner", "container": "folder"}}]


BACKEND_MB = 800    # this process: catalog, static game data, skin work (measured 745 MB held)
FRONTEND_MB = 250   # the raylib window: fonts, game UI textures, previews on screen
PREVIEW_WORKERS, PREVIEW_MB = 2, 900  # measured 660-1083 MB per worker holding bundles
TRACE = bool(os.environ.get("LIMBEX_TRACE"))
PREVIEW_IDLE_S = 90  # unused this long: preview workers exit and give their memory back
ENTITIES_MB = 2000   # the entity rebuild child (measured 1.7 GB peak: tables dropped once no kind needs them, gc between kinds)
SCAN_PROCS = 8       # more scan processes mostly add start-up cost (32 s at 8 vs 62 s at 4 for the whole cache)


def _preview_init(cab_map, version):
    """Preview workers: the asset map, and a lower priority than the window (on a 4-core laptop already busy, two
    preview builds made the window's frames stutter)."""
    from .. import unity
    from .lifetime import lower_priority
    unity.use_cab_map(cab_map, version)
    lower_priority()


class Server:
    def __init__(self, out, app_dir, base_dir=None):
        self.out, self.app_dir = out, Path(app_dir)
        self.base_dir = Path(base_dir) if base_dir else None  # where config.json may point elsewhere (cache.move)
        self.app_dir.mkdir(parents=True, exist_ok=True)
        self.wlock = threading.Lock()
        self.pool = ThreadPoolExecutor(16, thread_name_prefix="req")  # previews wait on their pool
        # grid thumbnails get their own request threads: a cold grid can't hold every request thread (the clicked
        # card's detail waited behind cards already scrolled away); which preview runs first is PreviewQueue's call
        self.thumbs = ThreadPoolExecutor(8, thread_name_prefix="thumb")
        from .prio import PreviewQueue
        self.pq = PreviewQueue(PREVIEW_WORKERS, self._exec_preview)
        self.jobs = JobManager(self.emit)
        self.cfg_path = self.app_dir / "config.json"
        self.config = dict(DEFAULT_CONFIG)
        try:
            self.config.update(json.loads(self.cfg_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        self.methods = dict(METHODS, **(DEBUG if os.environ.get("LIMBEX_DEBUG") else {}))
        self._catalog = None
        self.state = {}
        self._previews = None
        self.plock = threading.Lock()
        self.preview_used = 0.0
        self.apply_budget()

    def auto_budget(self):
        return str(self.config.get("memory_mb", "auto")) == "auto"

    def apply_budget(self):
        """One memory ledger shared by indexing, exports, previews and the two processes' own baselines. An explicit
        setting is the whole ledger. Auto: 60 % of the memory available now, plus what limbex already holds (its own
        processes are resident, so available memory doesn't include them: counting them again left a busy laptop
        with less than nothing for work)."""
        from .scheduler import Budget, default_budget
        held = BACKEND_MB + FRONTEND_MB + (PREVIEW_WORKERS * PREVIEW_MB if self._previews is not None else 0)
        total = default_budget(self.config.get("memory_mb", "auto"))
        self.budget = Budget(total + held if self.auto_budget() else total)
        self.budget.force("backend", BACKEND_MB)
        self.budget.force("frontend", FRONTEND_MB)
        if self._previews is not None:
            self.budget.force("previews", PREVIEW_WORKERS * PREVIEW_MB)

    def refresh_budget(self):
        """Auto only: re-read available memory; reservations already held are resident and stay counted."""
        from .scheduler import default_budget
        if self.auto_budget():
            self.budget.retotal(default_budget("auto") + sum(self.budget.held.values()))

    def prepare_heavy(self):
        """Before indexing or exporting: idle preview workers go (each holds a bundle's worth of memory), then the
        budget is re-read from what is available now."""
        with self.plock:
            if self._previews is not None and time.time() - self.preview_used > 2:
                self.drop_previews()
        self.refresh_budget()

    def memory_wait(self, job, stage):
        """A scheduler waiting callback that tells the window why nothing is happening."""
        def waiting(need, have):
            if need is None:
                job.progress(stage, 0, 0, "")  # back to the job's own stage
                return
            job.progress("memory", 0, 0, f"Waiting for memory: the next step needs about {need / 1000:.1f} GB and "
                                          f"{have / 1000:.1f} GB is available. Close other programs, or set a memory "
                                          "limit in Settings > Performance.")
        return waiting

    def previews(self):
        """Persistent pool for thumbnails/animations; workers keep recent bundles open."""
        with self.plock:
            if self._previews is None:
                from concurrent.futures import ProcessPoolExecutor
                from multiprocessing import get_context
                from .. import unity
                from .lifetime import worker_init
                self._previews = ProcessPoolExecutor(PREVIEW_WORKERS, mp_context=get_context("spawn"), initializer=worker_init,
                                                     initargs=(_preview_init, (self.catalog.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
                self.budget.force("previews", PREVIEW_WORKERS * PREVIEW_MB)
                threading.Thread(target=self._preview_reaper, daemon=True).start()
            self.preview_used = time.time()
            return self._previews

    def _preview_reaper(self):
        while True:
            time.sleep(min(PREVIEW_IDLE_S / 4, 5))
            with self.plock:
                if self._previews is None:
                    return
                if time.time() - self.preview_used > PREVIEW_IDLE_S:
                    self.drop_previews()
                    return

    def drop_previews(self):
        """Kill the preview workers (they hold bundles) and give their memory back. Call with plock held."""
        if self._previews is not None:
            for p in list((getattr(self._previews, "_processes", None) or {}).values()):
                p.kill()
            self._previews.shutdown(wait=False, cancel_futures=True)
            self._previews = None
        self.budget.give("previews")

    def run_preview(self, fn, *a, lane="thumb", key=None, mb=None):
        """Run in a preview worker, by priority (prio.PreviewQueue): lane "select" for the inspected entity,
        "prefetch" for thumbnails ahead of the scroll; identical keys in flight share one build. mb: its memory
        estimate (preview_mb), for admission alongside other previews."""
        return self.pq.run(fn, *a, lane=lane, key=key, mb=mb or PREVIEW_MB)

    def preview_mb(self, kind, key):
        """A preview's memory estimate, from the entry's bundles by the export scheduler's formula (catalog lookups
        only; cached per entry)."""
        cache = self.__dict__.setdefault("_pmb", {})
        if (kind, key) not in cache:
            from .. import kinds
            from .scheduler import estimate_mb
            mb = PREVIEW_MB
            try:
                if kind not in ("identity", "ego", "enemy", "npc", "story"):  # card art from a sprite: no estimate needed
                    cache[(kind, key)] = 600
                    return 600
                mod, e = kinds.get(kind), kinds.load(self.catalog, kind, key)
                srcs = (mod.anim_sources(self.catalog, e) if hasattr(mod, "anim_sources") else
                        [s] if (s := mod.anim_source(self.catalog, e)) else []) if e else []
                ests = [estimate_mb(os.path.getsize(s[0]), self.catalog.dep_bytes(s[0])) for s in srcs if s and os.path.exists(s[0])]
                if ests:
                    mb = max(ests)
            except Exception:
                pass
            cache[(kind, key)] = mb
        return cache[(kind, key)]

    def _exec_preview(self, fn, *a):
        from concurrent.futures.process import BrokenProcessPool
        for attempt in (0, 1):  # a crashed worker breaks the pool: start a fresh one once
            try:
                from .. import preview
                pool = self.previews()
                t0 = time.time()
                logging.info("preview start %s %s", getattr(fn, "__name__", fn), a[1:3])
                with self.plock:
                    self._inflight_previews = getattr(self, "_inflight_previews", 0) + 1
                try:
                    r, mb = pool.submit(preview.run_task, fn, *a).result()
                except BaseException:
                    with self.plock:
                        self._inflight_previews -= 1
                    raise
                mb, peaks = mb if isinstance(mb, tuple) else (mb, {})
                self.preview_used = time.time()
                logging.info("preview %s %s: %.1f s, worker %d MB %s", getattr(fn, "__name__", fn), a[1:3], time.time() - t0, mb, peaks or "")
                with self.plock:
                    if mb > PREVIEW_MB * 1.5:  # grown past its share (Windows keeps a worker's freed heap): a fresh pool
                        self._recycle = pool
                    self._inflight_previews -= 1
                    if getattr(self, "_recycle", None) is pool and self._inflight_previews == 0 and self._previews is pool:
                        logging.info("preview worker at %d MB: recycled (pool idle)", mb)  # killing it mid-task cost a retry
                        self.drop_previews(); self._recycle = None
                return r
            except BrokenProcessPool:
                with self.plock:
                    self.drop_previews()
                if attempt:
                    raise

    # ── output
    def emit(self, obj):
        line = json.dumps(obj, ensure_ascii=False, default=str)
        with self.wlock:
            self.out.write(line + "\n")
            self.out.flush()

    def save_config(self):
        tmp = self.cfg_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.config, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.cfg_path)

    @property
    def catalog(self):
        if self._catalog is None:
            import sqlite3
            from ..catalog import Catalog
            p = self.app_dir / "catalog.sqlite"
            try:
                self._catalog = Catalog(p)
                self._catalog.counts()
            except sqlite3.DatabaseError as e:  # damaged: it's a cache, rebuilt from the game; the bad copy stays aside
                logging.error("catalog damaged (%s): set aside, starting a fresh one", e)
                if self._catalog is not None:
                    self._catalog.close()  # Windows can't move an open file
                self._catalog = None
                stamp = time.strftime("%Y%m%d-%H%M%S")
                for suf in ("", "-wal", "-shm"):
                    if (self.app_dir / f"catalog.sqlite{suf}").exists():
                        os.replace(self.app_dir / f"catalog.sqlite{suf}", self.app_dir / f"catalog.sqlite.damaged-{stamp}{suf}")
                self._catalog = Catalog(p)
        return self._catalog

    # ── input
    def handle(self, line):
        line = line.strip()
        if not line:
            return
        try:
            req = json.loads(line)
            assert isinstance(req, dict)
        except (ValueError, AssertionError):
            return self.emit({"id": None, "error": {"code": "bad_request", "message": "Not a JSON object."}})
        rid = req.get("id")
        if req.get("v") != PROTOCOL:
            return self.emit({"id": rid, "error": {"code": "protocol_mismatch", "message": f"This engine speaks protocol {PROTOCOL}."}})
        fn = self.methods.get(req.get("method"))
        if not fn:
            return self.emit({"id": rid, "error": {"code": "unknown_method", "message": f"Unknown method {req.get('method')!r}."}})
        (self.thumbs if req.get("method") == "preview.thumb" else self.pool).submit(self._call, rid, fn, req.get("params") or {},
                                                                                     req.get("method"), time.perf_counter())

    def _call(self, rid, fn, params, name=None, t_in=None):
        t0 = time.perf_counter()
        try:
            self.emit({"id": rid, "result": fn(self, **params)})
        except Failure as f:
            self.emit({"id": rid, "error": {"code": f.code, "message": f.message, "detail": f.detail}})
        except TypeError as e:
            self.emit({"id": rid, "error": {"code": "bad_request", "message": str(e)}})
        except Exception as e:
            if self.state.get("shutdown"):  # requests still queued when the window closed: nobody is waiting for them
                return
            logging.exception("request failed")
            self.emit({"id": rid, "error": {"code": "internal", "message": f"Something went wrong: {e}"}})
        finally:
            if TRACE and t_in is not None:  # LIMBEX_TRACE=1: per request, time queued for a thread and time running
                t1 = time.perf_counter()
                with self.wlock, open(self.app_dir / "trace.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"t": round(t1, 3), "method": name, "key": params.get("key") or params.get("kind"),
                                        "queued_ms": round((t0 - t_in) * 1000, 1), "run_ms": round((t1 - t0) * 1000, 1)}) + "\n")

    def jobs_running(self):
        return bool(self.jobs.jobs)  # finished jobs leave the table

    def run(self, stdin):
        self.emit({"event": "hello", "protocol": PROTOCOL, "engine": ENGINE, "pid": os.getpid()})
        for line in stdin:
            if self.state.get("shutdown"):
                break
            self.handle(line)
        self.state["shutdown"] = True  # stdin closed (the window went): queued requests end quietly
        self.jobs.shutdown()
        if self._previews:
            for p in list((getattr(self._previews, "_processes", None) or {}).values()):
                p.kill()


# ── config, presets, cache
@method("config.get")
def config_get(s):
    return s.config


@method("config.set")
def config_set(s, values):
    s.config.update(values)
    s.save_config()
    if "memory_mb" in values:  # running jobs keep their reservations in the old ledger; new work uses the new one
        s.apply_budget()
    return s.config


def _preset_dir(s):
    d = s.app_dir / "presets"
    d.mkdir(exist_ok=True)
    return d


@method("preset.list")
def preset_list(s):
    out = list(BUILTIN_PRESETS)
    for f in sorted(_preset_dir(s).glob("*.json")):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return out


def _preset_file(s, name):
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in name).strip() or "preset"
    return _preset_dir(s) / f"{safe}.json"


@method("preset.save")
def preset_save(s, name, options):
    if any(p["name"] == name for p in BUILTIN_PRESETS):
        raise Failure("bad_request", "That name belongs to a built-in preset.")
    _preset_file(s, name).write_text(json.dumps({"name": name, "options": options}, ensure_ascii=False), encoding="utf-8")
    return True


@method("preset.delete")
def preset_delete(s, name):
    f = _preset_file(s, name)
    if f.exists():
        f.unlink()
    return True


def _size(p):
    return sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file()) if Path(p).exists() else 0


@method("cache.info")
def cache_info(s):
    parts = {"catalog": s.app_dir / "catalog.sqlite", "previews": s.app_dir / "previews", "skin": s.app_dir / "skin"}
    return {"dir": str(s.app_dir), "parts": {k: (v.stat().st_size if v.is_file() else _size(v)) for k, v in parts.items()}}


@method("cache.clear")
def cache_clear(s, parts=("previews",)):
    for p in parts:
        if p in ("previews", "skin"):
            shutil.rmtree(s.app_dir / p, ignore_errors=True)
    return cache_info(s)


# ── environment and catalog
@method("env.detect")
def env_detect(s):
    from .. import env
    s.state["env"] = env.detect(s.config)
    return s.state["env"]


@method("env.set")
def env_set(s, game_dir=None, cache_dir=None):
    if game_dir is not None:
        s.config["game_dir"] = game_dir
    if cache_dir is not None:
        s.config["cache_dir"] = cache_dir
    s.save_config()
    return env_detect(s)


def _workers(s):
    w = s.config.get("workers")
    n = int(w) if str(w).isdigit() else max(1, (os.cpu_count() or 2) - 1)
    return min(n, 61) if sys.platform == "win32" else n  # Windows ProcessPoolExecutor refuses more than 61


def _rescan(job, s):
    from .. import catalog, paths, unity
    e = s.state.get("env") or env_detect(s)
    if e["status"] != "ok":
        raise Failure(e["status"], e["fix"])
    if s.catalog.meta("demo"):  # tools/demo_data.py: invented entities, nothing to scan (a rescan would erase them)
        s.state["ready"] = True
        return {"changed": 0, "failed": 0, "total": 0, "entities": s.catalog.counts()["entities"]}
    v = unity.set_unity_version(paths.game_data(e["game"]))
    job.progress("index", 0, 0)
    from .lifetime import worker_init
    from .scheduler import Scheduler
    s.prepare_heavy()
    sched = Scheduler(min(_workers(s), SCAN_PROCS), s.budget, initializer=worker_init, initargs=(unity.use_cab_map, ({}, v)))
    sched.refresh, sched.waiting = s.refresh_budget, s.memory_wait(job, "index")
    job.pools = sched.pools  # cancel / shutdown kill these workers
    logging.info("rescan: scanning with %d processes, budget %d MB", sched.workers, s.budget.total)
    r = s.catalog.scan_with(sched, e["cache"], e["game"], progress=lambda d, t: job.progress("index", d, t),
                            cancelled=job.cancelled.is_set, warn=lambda j, m: job.log(f"{os.path.basename(j.unit)}: {m}", "warn"))
    job.check()
    if r["failed"]:
        job.log(f"{r['failed']} bundle(s) couldn't be read this time; they'll be retried on the next rescan (details: F1)", "warn")
    unity.use_cab_map(s.catalog.cab_map(), v)
    job.progress("entities", 0, 1)
    rebuilt = []
    logging.info("rescan: %d bundles re-read", r["changed"])
    if not catalog.entities_current(s.catalog, e["game"]):
        logging.info("entities: rebuilding in a child process")
        ex_pid = None  # in a child process: this one keeps answering the window (WAL)
        from concurrent.futures import ProcessPoolExecutor
        from multiprocessing import get_context
        s.budget.force("entities", ENTITIES_MB)
        s.pq.reserved_mb = ENTITIES_MB  # thumbnails mustn't take what the child is about to grow into
        ex = ProcessPoolExecutor(1, mp_context=get_context("spawn"), initializer=worker_init, initargs=(unity.use_cab_map, (s.catalog.cab_map(), v)))
        job.pools.append(ex)
        first = not sum(s.catalog.counts()["entities"].values())  # a first launch: categories usable one by one
        status = s.app_dir / "build_status.json"
        status.write_text("{}", encoding="utf-8")
        try:
            fut = ex.submit(catalog.rebuild_in_child, s.catalog.path, e["game"], False, first, str(status), str(s.app_dir / "build_focus"))
            logging.info("entities: child pid %s", [p.pid for p in (getattr(ex, "_processes", None) or {}).values()])
            seen = None
            while True:
                try:
                    rebuilt = fut.result(timeout=0.5)
                    break
                except TimeoutError:
                    try:
                        st = json.loads(status.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        continue
                    if st != seen:  # the window refreshes its tabs as categories become ready
                        seen = st
                        job.progress("entities", sum(v == "ready" for v in st.values()), len(st), json.dumps(st))
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
            s.budget.give("entities")
            s.pq.reserved_mb = 0
        job.check()
    s.catalog.meta("game", e["game"])
    from .. import skin
    if skin.status(s.app_dir / "skin")["missing"]:
        job.progress("skin", 0, 1)
        skin.extract(s.catalog, s.app_dir / "skin", lambda d, t: job.progress("skin", d, t))
    if r["changed"]:
        with s.plock:  # the asset map changed: start a fresh preview pool next time
            s.drop_previews()
    s.state["ready"] = True
    if rebuilt:
        s._subs_cache = s._clips_cache = None
    threading.Thread(target=_warm_lines, args=(s,), daemon=True).start()  # while the user looks at the grid
    return dict(r, rebuilt=rebuilt, entities=s.catalog.counts()["entities"])


def _warm_lines(s):
    try:
        _subs(s); _clip_index(s)
    except Exception:
        logging.exception("warming subtitles")
    try:  # the preview folder stays within its limit: least recently used entries go (they rebuild when seen again)
        mb = int(s.config.get("preview_cache_mb") or 0)
        if mb > 0:
            s.catalog.trim_previews(s.app_dir / "previews", mb * 1024 * 1024)
    except Exception:
        logging.exception("trimming previews")


@method("env.rescan")
def env_rescan(s):
    return {"job": s.jobs.start(_rescan, s)}


@method("catalog.status")
def catalog_status(s):
    c, st = s.catalog.counts(), s.catalog.state()
    return dict(c, ready=bool(s.state.get("ready")), indexed=bool(s.catalog.meta("game") and sum(c["entities"].values())),
                complete=st["complete"], pending=st["pending"], scan_errors=[list(e) for e in st["errors"][:10]],
                memory={"budget_mb": round(s.budget.total), "free_mb": round(s.budget.free()), "held": dict(s.budget.held)})


@method("catalog.focus")
def catalog_focus(s, kind):
    """The category the user is looking at: a first launch builds it next (after what it reads)."""
    (s.app_dir / "build_focus").write_text(kind, encoding="utf-8")
    return {}


def _build_states(s):
    try:
        return json.loads((s.app_dir / "build_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@method("catalog.kinds")
def catalog_kinds(s):
    from .. import kinds
    counts = s.catalog.counts()["entities"]
    st = _build_states(s) if s.jobs_running() else {}
    out = []
    for k, mod in kinds.REGISTRY.items():
        if not counts.get(k):  # not built yet (a first launch): listed with what it waits for
            if st:
                wait = [a for a in getattr(mod, "AFTER", ()) if not counts.get(a)]
                out.append({"kind": k, "name": mod.NAME, "count": 0, "state": st.get(k) or ("waiting" if wait else "queued"),
                            "waiting_for": [kinds.REGISTRY[a].NAME for a in wait], "facets": [], "contents": [], "art_variants": False,
                            "previews": getattr(mod, "PREVIEWS", True), "lines": False})
            continue
        vals = {}
        for f in s.catalog.facet_values(k):
            vals.setdefault(f["facet"], {})[f["value"]] = {"value": f["value"], "labels": f["labels"], "source": f["source"], "count": f["count"]}
        out.append({"kind": k, "name": mod.NAME, "count": counts[k],
                    "facets": [{"facet": f, "values": list(vals.get(f, {}).values())} for f in mod.FACETS],
                    "contents": [{"name": n, "label": l, "default": d} for n, l, d in mod.CONTENTS],
                    "art_variants": bool(getattr(mod, "ART", None)), "previews": getattr(mod, "PREVIEWS", True),
                    "lines": bool(getattr(mod, "LINES", False))})  # a two-state card art switch (UT1/UT3, awaken/corrosion)
    return out


@method("catalog.query")
def catalog_query(s, kind, filters=None, search=""):
    return s.catalog.cards(kind, filters or {}, search)


@method("entity.detail")
def entity_detail(s, kind, key):
    e = s.catalog.entity(kind, key)
    if not e:
        raise Failure("not_found", f"No {kind} {key}.")
    return e


def _need_ready(s):
    if not s.state.get("ready"):
        from .. import paths, unity
        g = s.catalog.meta("game")
        if not g or not s.catalog.counts()["bundles"]:
            raise Failure("not_ready", "The game hasn't been indexed yet.")
        try:
            v = unity.set_unity_version(paths.game_data(g))
        except Exception:  # install gone or a demo catalog: cached previews still work, extraction reports its own error
            v = unity.UnityPy.config.FALLBACK_UNITY_VERSION
        unity.use_cab_map(s.catalog.cab_map(), v)
        s.state["ready"] = True


@method("preview.thumb")
def preview_thumb(s, kind, key, variant="ut1", prefetch=False):
    """variant "ut3": the uptie 3 card art; an identity without one (base identities) answers its UT1 art. prefetch: a
    card ahead of the scroll (after visible ones; dropped when the window stops wanting it)."""
    from .. import preview
    from .prio import Deferred, Superseded
    _need_ready(s)
    lane = "prefetch" if prefetch else "thumb"
    try:
        mb = s.preview_mb(kind, key)
        f = preview.thumb(s.catalog, kind, key, s.app_dir, variant=variant,
                          run=lambda fn, *a: s.run_preview(fn, *a, lane=lane, key=("thumb", kind, key, variant), mb=mb))
        if f is None and variant != "ut1":
            return {"file": preview.thumb(s.catalog, kind, key, s.app_dir,
                                          run=lambda fn, *a: s.run_preview(fn, *a, lane=lane, key=("thumb", kind, key, "ut1"))), "variant": "ut1"}
    except Superseded:
        raise Failure("superseded", "The window no longer shows this card.")
    except Deferred:
        raise Failure("deferred", "Not enough memory free for this card's art right now; it's asked again shortly.")
    return {"file": f, "variant": variant}


@method("preview.focus")
def preview_focus(s, kind, keys):
    """The thumbnails the window wants now ([key, variant]: on screen and the prefetch ahead): queued others are
    dropped before they start."""
    s.pq.focus({("thumb", kind, k, v) for k, v in keys})
    return {}


@method("preview.anim")
def preview_anim(s, kind, key):
    from .. import preview
    _need_ready(s)
    from .prio import Superseded
    try:
        mb = s.preview_mb(kind, key)
        return preview.anim(s.catalog, kind, key, s.app_dir, run=lambda fn, *a: s.run_preview(fn, *a, lane="select", key=("anim", kind, key), mb=mb))
    except Superseded:
        raise Failure("superseded", "Another entity was selected before this preview started.")


_LINES_LOCK = threading.Lock()  # built once: the Audio tab's first requests arrive together


def _subs(s):
    from .. import lines, paths
    with _LINES_LOCK:
        if getattr(s, "_subs_cache", None) is None:
            s._subs_cache = lines.subtitles(paths.localize_dir(s.catalog.meta("game")))
    return s._subs_cache


def _clip_index(s):
    """{clip name: (assets bank, subsong index)} over every bank (voice.clip_index, cached in the app folder)."""
    from .. import paths, voice
    with _LINES_LOCK:
        if getattr(s, "_clips_cache", None) is None:
            idx = voice.clip_index(paths.bank_dirs(s.catalog.meta("game")), s.app_dir, _workers(s))
            s._clips_cache = {c: (b, i) for b, names in idx.items() for i, c in enumerate(names, 1)}
    return s._clips_cache


@method("lines.list")
def lines_list(s, kind, key):
    """Playable lines of an entry: a bank's clips (a story bank's in scene order, with speakers), an identity's voice
    lines, an announcer's lines; each with its subtitle in every language the game has."""
    from .. import kinds, lines, paths, voice
    _need_ready(s)
    e = kinds.load(s.catalog, kind, key)
    if e is None:
        raise Failure("not_found", f"No {kind} {key}.")
    loc, subs, out = paths.localize_dir(s.catalog.meta("game")), _subs(s), []
    if kind == "audio":
        bank = next((f for f in e.data["files"] if f.endswith(".assets.bank")), e.data["files"][0])
        story = {}
        if e.data.get("category") == "Story":  # the scene script names each line's clip, its speaker and text
            rows = [r for r in s.catalog.select(type="TextAsset", container_glob=f"*/Story/Effect/{key}.json")]
            clips = voice.story_effects(rows)
            text, who = lines.story_text(loc, key), lines.speakers(loc)
            for (_, line), clip in clips.items():
                t = text.get(line) or {}
                story[clip] = {"line": line, "text": t.get("text"), "speaker": who.get(t.get("model")) or ({"en": t["model"]} if t.get("model") else None)}
        for c in lines.bank_listing(bank):
            st = story.get(c["name"])
            out.append(dict(c, bank=bank, text=st["text"] if st else lines.text_for(subs, c["name"]),
                            speaker=st["speaker"] if st else None, order=st["line"] if st else 10 ** 6 + c["index"]))
        out.sort(key=lambda x: x.pop("order"))
        return {"lines": out}
    if kind == "story" and e.data.get("type") == "dialogue":  # every line in order; a voice where the scene script names one
        story = e.data["story"]
        text, who = lines.story_text(loc, story), lines.speakers(loc)
        clip_of = {}
        if e.data.get("voiced"):
            rows = s.catalog.select(type="TextAsset", container_glob=f"*/Story/Effect/{story}.json")
            clip_of = {line: clip for (_, line), clip in voice.story_effects(rows).items()}
        where = _clip_index(s) if clip_of else {}
        for line, t in sorted(text.items()):
            c = clip_of.get(line)
            x = {"name": f"{line + 1}", "text": t["text"], "speaker": who.get(t.get("model")) or ({"en": t["model"]} if t.get("model") else None)}
            if c and c in where:
                x.update(name=f"{line + 1} · {c}", bank=where[c][0], index=where[c][1])
            out.append(x)
        return {"lines": out}
    if kind == "identity":
        group = f"_{key}"
    elif kind == "resource" and e.data.get("announcer_id") is not None:
        group = f"_{e.data['announcer_id']}"
    else:
        return {"lines": []}
    where = _clip_index(s)
    for name, v in sorted(subs.items()):
        if v["group"].endswith(group) and name in where:
            b, i = where[name]
            out.append({"name": name, "bank": b, "index": i, "duration": None, "text": v["text"], "label": v["label"] or None})
    return {"lines": out}


@method("lines.decode")
def lines_decode(s, bank, index):
    """One clip as a WAV file (cached under the app folder's previews)."""
    from .. import lines, paths
    _need_ready(s)
    dirs = {str(d.resolve()) for d in paths.bank_dirs(s.catalog.meta("game"))}
    if str(Path(bank).resolve().parent) not in dirs or not bank.endswith(".bank"):
        raise Failure("bad_request", "Not one of the game's sound banks.")
    return {"file": lines.decode(bank, index, str(Path(s.app_dir) / "previews" / "audio"))}


@method("skin.status")
def skin_status(s):
    from .. import skin
    return skin.status(s.app_dir / "skin")


@method("skin.extract")
def skin_extract(s):
    from .. import skin

    def run(job):
        _need_ready(s)
        return skin.extract(s.catalog, s.app_dir / "skin", lambda d, t: job.progress("skin", d, t))
    return {"job": s.jobs.start(run)}


def _export_options(s, options):
    from ..export import Options
    merged = dict(s.config.get("export") or {}, **(options or {}))
    merged.setdefault("png", s.config.get("png", "fast"))
    return Options.from_dict(merged)


@method("export.plan")
def export_plan(s, selection, options=None):
    from .. import deps, export
    _need_ready(s)
    r = export.plan(s.catalog, selection, _export_options(s, options))
    r["converter"] = bool(deps.converter(s.config, s.app_dir)[0])
    return r


def _export_job(job, s, selection, o, out_dir):
    from .. import deps, export, unity
    from .lifetime import worker_init
    conv = None
    if o.formats != "original":
        conv = deps.converter(s.config, s.app_dir)[0]
        if not conv:
            raise Failure("converter_missing", "Converting to .skel needs the Spine converter. Get it in Settings, or export the original files only.")
    s.prepare_heavy()
    # the whole export in a child process (planning, units, the Spine post-pass ran in this one and held the
    # interpreter lock: queries tripled during an export); it gets the memory free in the ledger now, reserved here
    import shutil as _sh
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    budget = max(1000, round(s.budget.free()))
    s.budget.force("export", budget)
    prog, cancel = s.app_dir / f".export-{job.id}.json", s.app_dir / f".export-{job.id}.cancel"
    ex = ProcessPoolExecutor(1, mp_context=get_context("spawn"), initializer=worker_init,
                             initargs=(unity.use_cab_map, (s.catalog.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
    job.pools.append(ex)
    job.grace = 15.0  # a cancel reaches the child cooperatively: it stops its workers and removes its staging folder
    try:
        fut = ex.submit(export.run_in_child, s.catalog.path, selection, dict(o.__dict__), out_dir, budget, _workers(s), conv, job.id,
                        str(prog), str(cancel), unity.UnityPy.config.FALLBACK_UNITY_VERSION, s.auto_budget())
        seen, asked = None, None
        while True:
            try:
                return fut.result(timeout=0.25)
            except TimeoutError:
                pass
            if job.cancelled.is_set():
                if asked is None:
                    cancel.write_text("1"); asked = time.time()  # cooperative: the child cleans its staging folder
                elif time.time() - asked > 14:
                    raise export.Cancelled()
            try:
                p = json.loads(prog.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if p != seen:
                seen = p; job.progress(p["stage"], p["done"], p["total"], p.get("note", ""))
    except export.Cancelled:
        from .jobs import Cancelled
        _sh.rmtree(Path(out_dir) / f".limbex-partial-{job.id}", ignore_errors=True)
        raise Cancelled()
    except OSError as e:
        raise Failure("io_error", f"Couldn't write to {out_dir}: {e.strerror or e}")
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
        s.budget.give("export")
        for f in (prog, cancel):
            f.unlink(missing_ok=True)
        if job.cancelled.is_set():  # however it stopped (a kill skips the child's own cleanup): no partial output left
            for _ in range(10):  # a killed child's workers may still finish a file or two
                _sh.rmtree(Path(out_dir) / f".limbex-partial-{job.id}", ignore_errors=True)
                if not (Path(out_dir) / f".limbex-partial-{job.id}").exists():
                    break
                time.sleep(0.5)


@method("export.start")
def export_start(s, selection, options=None, out_dir=None):
    from .. import paths
    _need_ready(s)
    o = _export_options(s, options)
    s.config["export"] = {k: v for k, v in o.__dict__.items()}  # remember the user's choices
    out = out_dir or s.config.get("output_dir") or str(paths.default_output())
    s.config["output_dir"] = out
    s.save_config()
    return {"job": s.jobs.start(_export_job, s, selection, o, out)}


@method("deps.status")
def deps_status(s):
    from .. import deps
    return deps.status(s.config, s.app_dir)


def _fetch_job(job, s):
    from .. import deps
    job.progress("download", 0, 1)
    try:
        p = deps.fetch_converter(True, s.app_dir)
    except deps.ChecksumMismatch as e:
        raise Failure("checksum_mismatch", str(e))
    except OSError as e:
        raise Failure("download_failed", f"Couldn't download the converter: {e}")
    return {"path": str(p)}


@method("deps.fetch")
def deps_fetch(s, consent=False):
    """Converter download: the UI shows the licence notice first and passes consent=true once the user agrees."""
    from .. import spine
    if not consent:
        raise Failure("consent_required", spine.NOTICE, {"url": spine.RELEASE, "pin": spine.PIN, "sha256": spine.RELEASE_SHA256})
    return {"job": s.jobs.start(_fetch_job, s)}


@method("deps.pick")
def deps_pick(s, path):
    from pathlib import Path
    if not Path(path).is_file():
        raise Failure("not_found", "That file doesn't exist.")
    s.config["converter_path"] = str(path)
    s.save_config()
    from .. import deps
    return deps.status(s.config, s.app_dir)


@method("cache.move")
def cache_move(s, dir):
    """Point limbex at another data folder (applies when the backend restarts). The old folder is left as is: it is
    a cache, everything in it is rebuilt from the game; the settings come along."""
    import json
    from .. import paths
    new = paths.Path(dir)
    try:
        new.mkdir(parents=True, exist_ok=True)
        (new / "config.json").write_text(json.dumps({k: v for k, v in s.config.items() if k != "cache_dir_override"},
                                                    ensure_ascii=False, indent=1), encoding="utf-8")
        base = s.base_dir or s.app_dir
        f = base / "config.json"
        cfg = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        cfg["cache_dir_override"] = str(new) if new != base else None
        f.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as e:
        raise Failure("io_error", f"Couldn't use {dir}: {e.strerror or e}")
    return {"dir": str(new), "restart": True}


@method("job.cancel")
def job_cancel(s, job):
    return s.jobs.cancel(job)


@method("shutdown")
def shutdown(s):
    s.state["shutdown"] = True
    threading.Timer(0.2, lambda: (s.jobs.shutdown(), os._exit(0))).start()
    return True


# ── test-only
def _sleep(seconds):
    import time
    time.sleep(seconds)


def _sleep_job(job, seconds):
    import time
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    from .lifetime import worker_init
    ex = ProcessPoolExecutor(1, mp_context=get_context("spawn"), initializer=worker_init)
    job.pools.append(ex)
    fut = ex.submit(_sleep, seconds)
    while not ex._processes:
        time.sleep(0.02)
    job.log(f"worker pid {next(iter(ex._processes))}")
    while not fut.done():
        job.check()
        time.sleep(0.05)
    return {"slept": seconds}


@method("debug.sleep_job", debug=True)
def debug_sleep_job(s, seconds=30):
    return {"job": s.jobs.start(_sleep_job, seconds)}
