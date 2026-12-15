"""Run export/preview work units in worker processes without blowing up RAM.

Decoding a Unity bundle costs roughly 95 MB + 29 x its size (measured: a 327 MB bundle peaked at 7.9 GB), so units
are admitted against a memory budget, not just a worker count. A unit bigger than the whole budget runs alone. A unit
that crashes or runs out of memory is retried once, alone; then it fails with a reason and the rest carry on."""
import ctypes
import importlib
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from multiprocessing import get_context

BASE_MB, PER_MB = 95, 29
DEP_MB = 12   # per MB of dependency bundles: only what the unit references is decoded (fit on Hanafuda/LCB Ishmael)
SCAN_MB = 700  # peak per indexing process


def estimate_mb(bundle_bytes, dep_bytes=0):
    return BASE_MB + PER_MB * bundle_bytes / 1e6 + DEP_MB * dep_bytes / 1e6


def scan_procs(workers, budget_mb):
    return max(1, min(workers, int(budget_mb // SCAN_MB)))


def available_mb():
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
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return 8000.0  # shortcut: unknown OS (macOS) assumes 8 GB free; read vm_stat if macOS becomes a target


def default_budget(config_mb="auto"):
    return float(config_mb) if str(config_mb).replace(".", "").isdigit() else 0.6 * available_mb()


def invoke(fn, args):
    mod, name = fn.split(":")
    try:
        return getattr(importlib.import_module(mod), name)(**args)
    finally:
        from .. import unity
        unity.release_memory()


@dataclass
class Result:
    job: object
    ok: bool
    value: object = None
    error: str = ""
    attempts: int = 1


class Scheduler:
    def __init__(self, workers, budget_mb, limits=None, executor=None, initializer=None, initargs=()):
        self.workers, self.budget, self.limits = max(1, workers), budget_mb, limits or {}
        self.executor = executor or (lambda n: ProcessPoolExecutor(n, mp_context=get_context("spawn"),
                                                                   initializer=initializer, initargs=initargs))
        self.pools = []  # live executors, so a job can kill their processes on cancel

    def run(self, jobs, progress=None, cancelled=lambda: False):
        queue = [(j, 1, False) for j in sorted(jobs, key=lambda j: -j.bundle_bytes)]  # big first: better packing
        results, inflight, done = [], {}, 0
        ex = self.executor(self.workers); self.pools.append(ex)
        try:
            while (queue or inflight) and not (cancelled() and not inflight):
                used = sum(estimate_mb(j.bundle_bytes, j.dep_bytes) for j, _, _ in inflight.values())
                alone = any(a for _, _, a in inflight.values())
                i = 0
                while i < len(queue) and not cancelled() and not alone and len(inflight) < self.workers:
                    j, attempt, solo = queue[i]
                    need = estimate_mb(j.bundle_bytes, j.dep_bytes)
                    lim = self.limits.get(j.args.get("_limit", "decode"))
                    busy = sum(1 for k, _, _ in inflight.values() if k.args.get("_limit", "decode") == j.args.get("_limit", "decode"))
                    giant = solo or need > self.budget
                    if giant and inflight:
                        break  # a giant waits for the floor to clear; admitting smaller ones would starve it
                    if not giant and used + need > self.budget or (lim and busy >= lim):
                        i += 1
                        continue
                    queue.pop(i)
                    inflight[ex.submit(invoke, j.fn, {k: v for k, v in j.args.items() if k != "_limit"})] = (j, attempt, giant)
                    used += need
                    if giant:
                        alone = True
                if not inflight:
                    if queue and not cancelled():  # nothing fits: force the smallest so we never deadlock
                        j, attempt, solo = queue.pop()
                        inflight[ex.submit(invoke, j.fn, {k: v for k, v in j.args.items() if k != "_limit"})] = (j, attempt, True)
                    continue
                finished, _ = wait(list(inflight), timeout=0.2, return_when=FIRST_COMPLETED)
                broken = False
                for fu in finished:
                    j, attempt, solo = inflight.pop(fu)
                    try:
                        results.append(Result(j, True, fu.result(), attempts=attempt))
                    except BrokenProcessPool as e:
                        broken = True
                        if not self._retry(queue, results, j, attempt, f"worker crashed ({e})"):
                            continue
                    except BaseException as e:  # noqa: BLE001 - a worker's MemoryError arrives as an exception here
                        if not self._retry(queue, results, j, attempt, f"{type(e).__name__}: {e}"):
                            continue
                    done += 1
                    progress and progress(done, len(jobs))
                if broken:  # every other unit in that pool died too: requeue them alone, rebuild the pool
                    for fu, (j, attempt, solo) in list(inflight.items()):
                        if self._retry(queue, results, j, attempt, "worker crashed"):
                            done += 1
                    inflight.clear()
                    self.kill()
                    ex = self.executor(self.workers); self.pools.append(ex)
        finally:
            if cancelled():
                self.kill()
            for p in self.pools:
                p.shutdown(wait=not cancelled(), cancel_futures=True)
            self.pools.clear()
        return results

    def _retry(self, queue, results, j, attempt, err):
        """-> True if the unit is now finally failed (counts as done), False if it was requeued to run alone."""
        if attempt >= 2:
            results.append(Result(j, False, error=err, attempts=attempt))
            return True
        queue.append((j, attempt + 1, True))
        return False

    def kill(self):
        for ex in self.pools:
            for p in list((getattr(ex, "_processes", None) or {}).values()):
                try:
                    p.kill()
                except Exception:
                    pass
