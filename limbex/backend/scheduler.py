"""Run export/preview work units in worker processes without blowing up RAM.

Decoding a Unity bundle costs roughly 95 MB + 29 x its size (measured: a 327 MB bundle peaked at 7.9 GB), so units
are admitted against a memory budget, not just a worker count. A unit bigger than the whole budget runs alone. A unit
that crashes or runs out of memory is retried once, alone; then it fails with a reason and the rest carry on."""
import ctypes
import importlib
import itertools
import os
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from multiprocessing import get_context

BASE_MB, PER_MB = 95, 29
DEP_MB = 12   # per MB of dependency bundles: only what the unit references is decoded (fit on Hanafuda/LCB Ishmael)
STARVE_S = 3   # how long others' reservations may sit unchanged before this run's smallest unit runs alone


def estimate_mb(bundle_bytes, dep_bytes=0):
    return BASE_MB + PER_MB * bundle_bytes / 1e6 + DEP_MB * dep_bytes / 1e6


def available_mb():
    fake = os.environ.get("LIMBEX_DEBUG_AVAILABLE_MB")  # development: pretend the machine is this short of memory
    if fake:
        return float(fake)
    if sys.platform == "win32":
        class MS(ctypes.Structure):
            _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                        ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
        m = MS(); m.len = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.avail / 2**20
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                free = int(line.split()[1]) / 1024
                cg = _cgroup_free_mb()  # a container / systemd scope limit is lower than what the host has free
                return min(free, cg) if cg is not None else free
    except OSError:
        pass
    return 8000.0  # shortcut: unknown OS (macOS) assumes 8 GB free; read vm_stat if macOS becomes a target


def _cgroup_free_mb(root="/sys/fs/cgroup", self_cgroup="/proc/self/cgroup"):
    """cgroup v2 memory.max - memory.current for this process's group, or None if unlimited / not available."""
    try:
        rel = next(l.split("::", 1)[1].strip() for l in open(self_cgroup) if l.startswith("0::"))
        d = os.path.join(root, rel.lstrip("/"))
        lim = open(os.path.join(d, "memory.max")).read().strip()
        if lim == "max":
            return None
        return (int(lim) - int(open(os.path.join(d, "memory.current")).read())) / 2**20
    except (OSError, StopIteration, ValueError):
        return None


def default_budget(config_mb="auto"):
    """An explicit setting (Settings > Memory) as given; auto: 60 % of the memory available right now. Never more:
    on a machine busy with other programs limbex waits for memory instead of pushing them into the page file."""
    if str(config_mb).replace(".", "").isdigit():
        return float(config_mb)
    return 0.6 * available_mb()


class Budget:
    """One memory ledger for the whole backend: export and scan units, preview workers and fixed baselines take
    from it, so concurrent work can't add up past the total even when each part keeps its own limit."""

    def __init__(self, total_mb):
        self.total, self.held, self.lock = float(total_mb), {}, threading.Lock()

    def take(self, key, mb):
        with self.lock:
            if sum(self.held.values()) + mb > self.total:
                return False
            self.held[key] = mb
            return True

    def retotal(self, total_mb):
        with self.lock:
            self.total = float(total_mb)

    def force(self, key, mb):  # admitted regardless (a lone giant, interactive previews); still counted
        with self.lock:
            self.held[key] = mb

    def give(self, key):
        with self.lock:
            self.held.pop(key, None)

    def free(self):
        with self.lock:
            return self.total - sum(self.held.values())


def need_mb(j):
    return j.mb or estimate_mb(j.bundle_bytes, j.dep_bytes)


def invoke(fn, args):
    mod, name = fn.split(":")
    try:
        return getattr(importlib.import_module(mod), name)(**args)
    finally:
        from .. import unity
        unity.release_memory()


def invoke_measured(fn, args):
    """Worker entry: run a unit, sampling this worker's memory while it runs. -> (value, peak MB): the scheduler
    corrects its estimates by what units really take (they ran past them on Windows)."""
    from ..preview import worker_mb
    start = worker_mb()  # the worker's own baseline (Python, UnityPy, what it kept) isn't the unit's
    peak, stop = [start], threading.Event()

    def sample():
        while not stop.wait(0.2):
            peak[0] = max(peak[0], worker_mb())
    t = threading.Thread(target=sample, daemon=True)
    t.start()
    try:
        value = invoke(fn, args)
        return value, BASE_MB + max(0.0, max(peak[0], worker_mb()) - start)
    finally:
        stop.set()


MAX_FACTOR = 4.0  # corrections stop here: one odd unit shouldn't serialize a whole export


@dataclass
class Result:
    job: object
    ok: bool
    value: object = None
    error: str = ""
    attempts: int = 1


class Scheduler:
    _ids = itertools.count()

    def __init__(self, workers, budget, limits=None, executor=None, initializer=None, initargs=()):
        """budget: MB, or a shared Budget."""
        self.workers, self.limits = max(1, workers), limits or {}
        self.budget = budget if isinstance(budget, Budget) else Budget(budget)
        self.executor = executor or (lambda n: ProcessPoolExecutor(n, mp_context=get_context("spawn"),
                                                                   initializer=initializer, initargs=initargs))
        self.pools = []  # live executors, so a job can kill their processes on cancel
        self.warn = None  # default warn callback for run()
        self.refresh = None  # recompute an auto budget from current free memory (the backend sets it)
        self.factor = 1.0    # what units really took / their estimates (the worst seen), applied to later admissions
        self.waiting = None  # default waiting callback for run()

    def run(self, jobs, progress=None, cancelled=lambda: False, warn=None, on_result=None, waiting=None):
        """warn(job, message): a unit bigger than the budget runs alone (free memory permitting).
        on_result(Result): each result as it finishes. waiting(need MB, available MB): nothing fits and the machine
        can't take even the smallest unit, so the run pauses (rechecking) until it can or is cancelled;
        waiting(None, None) once it goes on. Without it such a unit fails with the reason."""
        warn, waiting = warn or self.warn, waiting or self.waiting
        paused = False
        queue = [(j, 1, False) for j in sorted(jobs, key=lambda j: -need_mb(j))]  # big first: better packing
        need_of = lambda j: need_mb(j) * self.factor  # noqa: E731
        results, inflight, done, waited = [], {}, 0, 0
        tag = f"run{next(self._ids)}"

        def finish(r):
            nonlocal done
            results.append(r)
            on_result and on_result(r)
            done += 1
            progress and progress(done, len(jobs))

        def submit(j, attempt, giant, need):
            key = f"{tag}:{id(j)}:{attempt}"
            if giant:
                self.budget.force(key, need)
            fu = ex.submit(invoke_measured, j.fn, {k: v for k, v in j.args.items() if k != "_limit"})
            inflight[fu] = (j, attempt, giant, key)
        ex = self.executor(self.workers); self.pools.append(ex)
        seen = None  # others' reservations when this run last had to wait
        try:
            while (queue or inflight) and not (cancelled() and not inflight):
                if cancelled():  # stop now: units still running are killed (finishing them kept writing after a cancel)
                    self.kill()
                    break
                alone = any(g for _, _, g, _ in inflight.values())
                i = 0
                while i < len(queue) and not cancelled() and not alone and len(inflight) < self.workers:
                    j, attempt, solo = queue[i]
                    need = need_of(j)
                    lim = self.limits.get(j.args.get("_limit", "decode"))
                    busy = sum(1 for k, _, _, _ in inflight.values() if k.args.get("_limit", "decode") == j.args.get("_limit", "decode"))
                    if need > self.budget.total and self.refresh:  # an auto budget may have grown since it was set
                        self.refresh()
                    giant = solo or need > self.budget.total
                    if giant and need > self.budget.total:
                        free = available_mb()
                        if need > free and waiting:  # pause and say why; recheck below
                            if not paused or time.time() - waited > STARVE_S:
                                waiting(need, free)
                                paused, waited = True, time.time()
                            time.sleep(0.05)
                            break
                        if need > free:  # no lower-memory way left: say so instead of overrunning the machine
                            queue.pop(i)
                            finish(Result(j, False, error=f"needs about {need / 1000:.1f} GB of memory; the budget is "
                                          f"{self.budget.total / 1000:.1f} GB and only {free / 1000:.1f} GB is free. Close "
                                          "other programs or raise the memory limit in Settings.", attempts=0))
                            continue
                    if giant and inflight:
                        break  # a giant waits for the floor to clear; admitting smaller ones would starve it
                    if lim and busy >= lim:
                        i += 1
                        continue
                    if not giant:
                        key = f"{tag}:{id(j)}:{attempt}"
                        if not self.budget.take(key, need):
                            i += 1
                            continue
                        queue.pop(i)
                        fu = ex.submit(invoke_measured, j.fn, {k: v for k, v in j.args.items() if k != "_limit"})
                        inflight[fu] = (j, attempt, False, key)
                        continue
                    queue.pop(i)
                    if need > self.budget.total and warn:
                        warn(j, f"needs about {need / 1000:.1f} GB, more than the {self.budget.total / 1000:.1f} GB "
                                "memory budget; running it on its own")
                    submit(j, attempt, True, need)
                    alone = True
                if not inflight:
                    if queue and not cancelled():  # others hold the budget (previews, another job): wait for room...
                        held = set(self.budget.held)
                        if held != seen:  # ...counting from their last change: busy neighbours are progress
                            seen, waited = held, 0
                        waited = waited or time.time()
                        if time.time() - waited > STARVE_S:  # ...but not forever
                            if self.refresh:  # an auto budget follows what's available now; then try again normally
                                before = self.budget.total
                                self.refresh()
                                if self.budget.total > before:
                                    waited = 0
                                    continue
                            j, attempt, solo = queue[-1]  # the smallest (big first)
                            need, free = need_mb(j), available_mb()
                            if need > free and waiting:  # pause and say why, rather than crawl or oversubscribe
                                waiting(need, free)
                                paused, waited = True, time.time()
                                time.sleep(0.05)
                                continue
                            queue.pop()
                            if paused:
                                waiting(None, None)
                                paused = False
                            if need > free:
                                finish(Result(j, False, error=f"needs about {need / 1000:.1f} GB of memory and only "
                                              f"{free / 1000:.1f} GB is free. Close other programs or raise the memory "
                                              "limit in Settings, and try again.", attempts=0))
                            else:  # the machine has room for it even though the budget is held: run it on its own
                                submit(j, attempt, True, need)
                            waited = 0
                        else:
                            time.sleep(0.05)
                    continue
                waited = 0
                if paused:  # work started again (memory freed, or the budget was raised)
                    waiting(None, None)
                    paused = False
                finished, _ = wait(list(inflight), timeout=0.2, return_when=FIRST_COMPLETED)
                broken = False
                for fu in finished:
                    j, attempt, solo, key = inflight.pop(fu)
                    self.budget.give(key)
                    try:
                        value, peak = fu.result()
                        est = need_mb(j)
                        if est and peak > est * self.factor:  # it took more than estimated: correct the rest
                            self.factor = min(MAX_FACTOR, peak / est)
                        finish(Result(j, True, value, attempts=attempt))
                    except BrokenProcessPool as e:
                        broken = True
                        self._retry(queue, finish, j, attempt, f"worker crashed ({e})")
                    except BaseException as e:  # noqa: BLE001 - a worker's MemoryError arrives as an exception here
                        self._retry(queue, finish, j, attempt, f"{type(e).__name__}: {e}")
                if broken:  # every other unit in that pool died too: requeue them alone, rebuild the pool
                    for fu, (j, attempt, solo, key) in list(inflight.items()):
                        self.budget.give(key)
                        self._retry(queue, finish, j, attempt, "worker crashed")
                    inflight.clear()
                    self.kill()
                    ex = self.executor(self.workers); self.pools.append(ex)
        finally:
            for _, _, _, key in inflight.values():
                self.budget.give(key)
            if cancelled():
                self.kill()
            for p in self.pools:
                p.shutdown(wait=not cancelled(), cancel_futures=True)
            self.pools.clear()
        return results

    def _retry(self, queue, finish, j, attempt, err):
        """Requeue the unit to run alone once; the second failure is final."""
        if attempt >= 2:
            finish(Result(j, False, error=err, attempts=attempt))
        else:
            queue.append((j, attempt + 1, True))

    def kill(self):
        for ex in self.pools:
            for p in list((getattr(ex, "_processes", None) or {}).values()):
                try:
                    p.kill()
                except Exception:
                    pass
