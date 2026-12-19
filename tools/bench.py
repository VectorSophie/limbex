"""Benchmark limbex's backend the way the app drives it (JSON lines), dev venv or packaged runtime.

  python tools/bench.py --game DIR --cache DIR [--scope one|sinner|all] [--workers 2,4,8] [--budget 8000,16000]
                        [--runtime dev|packaged|PATH] [--out results.md]

Per runtime: cold = fresh app dir (index the game, then export), warm = the same export again. Reports wall time,
peak PSS of the backend's whole process tree, files and bytes written. Uses your own install; writes nothing into it.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCOPES = {"one": {"keys": ["10813"]}, "sinner": {"filters": {"sinner": ["8"]}}, "all": {}}


def runtime(name):
    if name == "dev":
        return sys.executable
    if name == "packaged":
        exe = "python.exe" if sys.platform == "win32" else "python3"
        found = sorted(ROOT.glob(f"dist/limbex-*/runtime/**/{exe}"))
        assert found, "no unpacked package in dist/ (run packaging/build.py)"
        return str(found[0])
    return name


def tree_pss_kb(pid):
    """-> (PSS, anonymous PSS) in kB; file-backed pages (mapped bundles, libraries) are reclaimable, anon is not."""
    pids, total, anon = [pid], 0, 0
    for k in pids:
        try:
            for t in os.listdir(f"/proc/{k}/task"):  # children of every thread (pools are started off the main thread)
                pids += [int(c) for c in open(f"/proc/{k}/task/{t}/children").read().split()]
            for line in open(f"/proc/{k}/smaps_rollup"):
                if line.startswith("Pss:"):
                    total += int(line.split()[1])
                elif line.startswith("Pss_Anon:"):
                    anon += int(line.split()[1])
        except OSError:
            pass
    return total, anon


def _win_tree(pid):
    """Windows: (private bytes, working set, cpu seconds) summed over pid and its descendants."""
    import ctypes
    from ctypes import wintypes as W
    k, ps = ctypes.windll.kernel32, ctypes.windll.psapi

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD), ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", W.LONG),
                    ("dwFlags", W.DWORD), ("szExeFile", W.WCHAR * 260)]

    class PMC(ctypes.Structure):
        _fields_ = [("cb", W.DWORD), ("PageFaultCount", W.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t), ("PrivateUsage", ctypes.c_size_t)]
    snap = k.CreateToolhelp32Snapshot(2, 0)
    kids, e = {}, PE()
    e.dwSize = ctypes.sizeof(PE)
    ok = k.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        kids.setdefault(e.th32ParentProcessID, []).append(e.th32ProcessID)
        ok = k.Process32NextW(snap, ctypes.byref(e))
    k.CloseHandle(snap)
    pids, priv, ws, cpu = [pid], 0, 0, 0.0
    for q in pids:
        pids += kids.get(q, [])
        h = k.OpenProcess(0x1000 | 0x0010, False, q)
        if not h:
            continue
        m = PMC(); m.cb = ctypes.sizeof(PMC)
        if ps.GetProcessMemoryInfo(h, ctypes.byref(m), m.cb):
            priv += m.PrivateUsage; ws += m.WorkingSetSize
        t = [W.FILETIME() for _ in range(4)]
        if k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
            cpu += sum((x.dwHighDateTime << 32 | x.dwLowDateTime) for x in t[2:]) / 1e7
        k.CloseHandle(h)
    return priv, ws, cpu


def _win_busy_seconds():
    """Windows: CPU seconds the whole machine has spent busy (all cores) since boot."""
    import ctypes
    from ctypes import wintypes as W
    idle, kern, user = W.FILETIME(), W.FILETIME(), W.FILETIME()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
    v = lambda x: (x.dwHighDateTime << 32 | x.dwLowDateTime) / 1e7  # noqa: E731
    return v(kern) + v(user) - v(idle)  # kernel time includes idle time


def _linux_cpu(pid):
    pids, cpu = [pid], 0.0
    for k in pids:
        try:
            for t in os.listdir(f"/proc/{k}/task"):
                pids += [int(c) for c in open(f"/proc/{k}/task/{t}/children").read().split()]
            f = open(f"/proc/{k}/stat").read().rsplit(")", 1)[1].split()
            # own time + reaped children's (exited workers would otherwise take their CPU time with them)
            cpu += (int(f[11]) + int(f[12]) + int(f[13]) + int(f[14])) / os.sysconf("SC_CLK_TCK")
        except OSError:
            pass
    return cpu


def busy_cores(samples, cpus, window=1.0):
    """Peak busy cores from (wall s, busy CPU s) samples: the busiest stretch of at least `window` seconds, capped at the
    machine's logical CPUs (Windows' system times move in ~15.6 ms ticks, so short stretches over-read)."""
    best, j = 0.0, 0
    for i in range(len(samples)):
        while j < i and samples[i][0] - samples[j + 1][0] >= window:
            j += 1
        dt = samples[i][0] - samples[j][0]
        if dt >= window:
            best = max(best, (samples[i][1] - samples[j][1]) / dt)
    return min(best, float(cpus))


class Backend:
    def __init__(self, py, app_dir):
        self.p = subprocess.Popen([py, "-I", "-m", "limbex.backend", "--app-dir", app_dir], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self.n, self.peak, self.anon, self.cores, self.cpu_now = 0, 0, 0, 0.0, 0.0
        threading.Thread(target=self._sample, daemon=True).start()
        self.until(lambda m: m.get("event") == "hello")

    def _sample(self):
        """Peak memory of the backend's process tree (Linux: PSS and its anonymous part; Windows: working set and
        private bytes) and busy cores (CPU seconds per wall second over at least 1 s), every 0.2 s."""
        self.hist = []
        while self.p.poll() is None:
            try:
                if sys.platform == "win32":  # CPU is system-wide here: Windows keeps no CPU time for exited children
                    priv, ws, _ = _win_tree(self.p.pid)
                    mem, nonrec, cpu = ws // 1024, priv // 1024, _win_busy_seconds()
                else:
                    mem, nonrec = tree_pss_kb(self.p.pid)
                    cpu = _linux_cpu(self.p.pid)
            except Exception:
                time.sleep(0.2); continue
            now = time.time()
            self.peak, self.anon = max(self.peak, mem), max(self.anon, nonrec)
            self.hist = self.hist[-50:] + [(now, cpu)]  # 10 s of samples: enough for a 1 s window
            self.cores = max(self.cores, busy_cores(self.hist, os.cpu_count() or 1))
            self.cpu_now = cpu
            time.sleep(0.2)

    def until(self, pred):
        for line in self.p.stdout:
            m = json.loads(line)
            if pred(m):
                return m
        raise RuntimeError("backend exited")

    def call(self, method, **params):
        self.n += 1
        self.p.stdin.write(json.dumps({"v": 1, "id": self.n, "method": method, "params": params}) + "\n")
        self.p.stdin.flush()
        r = self.until(lambda m, i=self.n: m.get("id") == i)
        if "error" in r:
            raise RuntimeError(f"{method}: {r['error']}")
        return r["result"]

    def job(self, method, **params):
        jid = self.call(method, **params)["job"]
        d = self.until(lambda m: m.get("event") == "job.done" and m.get("job") == jid)
        if not d.get("ok"):
            raise RuntimeError(f"{method}: {d.get('error')}")
        return d["result"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(30)


def measure(be, fn):
    time.sleep(0.5)  # a sample before the work starts, so CPU deltas cover it
    be.peak, be.anon, be.cores, be.hist, t, c0 = 0, 0, 0.0, [], time.time(), be.cpu_now
    r = fn()
    time.sleep(0.5)
    wall = time.time() - t
    return r, wall - 1.0, f"{be.peak // 1024} | {be.anon // 1024} | {be.cores:.1f} | {(be.cpu_now - c0) / wall:.1f}"


def du_mb(p):
    p = Path(p)
    if p.is_file():
        return p.stat().st_size / 1e6
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e6 if p.exists() else 0.0


def export(be, scope, out):
    s = SCOPES[scope]
    ents = be.call("catalog.query", kind="identity", filters=s.get("filters", {}))
    sel = [{"kind": e["kind"], "key": e["key"]} for e in ents if "keys" not in s or e["key"] in s["keys"]]
    r = be.job("export.start", selection=sel, options={"container": "folder", "formats": "original"}, out_dir=str(out))
    files = [p for p in Path(out).rglob("*") if p.is_file()]
    return len(sel), r, len(files), sum(p.stat().st_size for p in files)


def preflight(min_free_mb, max_load):
    """-> (ok, description). Refuses to benchmark a machine that is busy: low available memory or high CPU load
    would both disturb its user and produce meaningless numbers."""
    import platform
    sys.path.insert(0, str(ROOT))
    from limbex.backend import scheduler
    free, cpus = scheduler.available_mb(), os.cpu_count() or 1
    t0 = _win_busy_seconds() if sys.platform == "win32" else None
    if sys.platform == "win32":
        time.sleep(2.0)
        load = (_win_busy_seconds() - t0) / 2.0 / cpus
    else:
        load = os.getloadavg()[0] / cpus
    desc = (f"{platform.system()} {platform.release()}, {platform.processor() or platform.machine()}, {cpus} logical CPUs, "
            f"{free / 1000:.1f} GB available, CPU load {load * 100:.0f} %")  # ASCII: Windows consoles may be cp949
    reasons = ([f"only {free / 1000:.1f} GB available (needs {min_free_mb / 1000:.1f} GB)"] if free < min_free_mb else []) + \
              ([f"CPU already {load * 100:.0f} % busy (limit {max_load * 100:.0f} %)"] if load > max_load else [])
    return not reasons, desc + ("" if not reasons else " -- not running: " + "; ".join(reasons))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--scope", default="sinner", choices=SCOPES)
    ap.add_argument("--workers", default="auto")
    ap.add_argument("--budget", default="auto")
    ap.add_argument("--runtime", default="dev")
    ap.add_argument("--out")
    ap.add_argument("--extras", action="store_true", help="also: warm start, cache sizes, one animation export")
    ap.add_argument("--min-free-mb", type=float, default=6000, help="preflight: refuse below this much available memory")
    ap.add_argument("--max-load", type=float, default=0.25, help="preflight: refuse above this CPU load (0-1)")
    a = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")  # a cp949 console must not lose the results
    ok, machine = preflight(a.min_free_mb, a.max_load)
    print(machine, flush=True)
    if not ok:
        sys.exit(2)
    mem = ("peak working set MB", "peak private MB") if sys.platform == "win32" else ("peak PSS MB", "peak anon MB")
    cores = ("peak cores busy (system)", "avg cores busy (system)") if sys.platform == "win32" else ("peak cores busy", "avg cores busy")
    rows = [f"| runtime | run | scope | workers | budget MB | wall s | {mem[0]} | {mem[1]} | {cores[0]} | {cores[1]} | items | files | MB written | failed |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for rt in a.runtime.split(","):
        py = runtime(rt)
        app_dir = tempfile.mkdtemp(prefix="limbex-bench-")
        try:
            be = Backend(py, app_dir)
            be.call("env.set", game_dir=a.game, cache_dir=a.cache)
            r, wall, pss = measure(be, lambda: be.job("env.rescan"))
            rows.append(f"| {rt} | cold index | - | auto | - | {wall:.1f} | {pss} | {r.get('entities')} | - | - | - |")
            r, wall, pss = measure(be, lambda: be.job("env.rescan"))
            rows.append(f"| {rt} | warm rescan | - | auto | - | {wall:.1f} | {pss} | {r.get('entities')} | - | - | - |")
            first = True
            for w in a.workers.split(","):
                for b in a.budget.split(","):
                    be.call("config.set", values={"workers": w, "memory_mb": b})
                    for run in (("cold", "warm") if first else ("warm",)):
                        out = Path(tempfile.mkdtemp(prefix="limbex-bench-out-"))
                        try:
                            (n, r, files, size), wall, pss = measure(be, lambda: export(be, a.scope, out))
                        finally:
                            shutil.rmtree(out, ignore_errors=True)
                        rows.append(f"| {rt} | {run} export | {a.scope} | {w} | {b} | {wall:.1f} | {pss} | {n} | {files} | "
                                    f"{size / 1e6:.0f} | {len(r['failed'])} |")
                        print(rows[-1], flush=True)
                    first = False
            if a.extras:  # bounded: one identity's animations previewed, one action exported, then a warm start
                out = Path(tempfile.mkdtemp(prefix="limbex-bench-out-"))
                try:
                    r, wall, pss = measure(be, lambda: be.job("skin.extract"))
                    rows.append(f"| {rt} | interface resources (first launch) | - | - | - | {wall:.1f} | {pss} | - | - | - | - |")
                    r, wall, pss = measure(be, lambda: be.call("preview.anim", kind="identity", key="10109"))
                    rows.append(f"| {rt} | first animation preview | 10109 | - | - | {wall:.1f} | {pss} | {len(r['clips'])} clips | - | - | - |")
                    sel = [{"kind": "identity", "key": "10109", "anim": {"actions": ["S3"]}}]
                    opts = {"container": "folder", "contents": {"identity": ["animations"]}}
                    r, wall, pss = measure(be, lambda: be.job("export.start", selection=sel, options=opts, out_dir=str(out)))
                    frames = len(list(out.rglob("frame_*.png")))
                    rows.append(f"| {rt} | animation export | 10109 S3, all variants | - | - | {wall:.1f} | {pss} | {frames} frames | "
                                f"- | {du_mb(out):.0f} | {len(r['failed'])} |")
                finally:
                    shutil.rmtree(out, ignore_errors=True)
                be.close()
                t = time.time()
                be = Backend(py, app_dir)
                st = be.call("catalog.status")
                rows.append(f"| {rt} | warm start (to catalog ready) | - | - | - | {time.time() - t:.1f} | - | - | - | - | "
                            f"{sum(st['entities'].values())} entities | - | - | - |")
                d = Path(app_dir)
                rows.append(f"| {rt} | data folder | - | - | - | - | - | - | - | - | catalog {du_mb(d / 'catalog.sqlite'):.0f} MB, "
                            f"previews {du_mb(d / 'previews'):.0f} MB, skin {du_mb(d / 'skin'):.0f} MB | - | - | - |")
                print("\n".join(rows[-4:]), flush=True)
            be.close()
        finally:
            shutil.rmtree(app_dir, ignore_errors=True)
    print("\n".join(rows))
    if a.out:
        Path(a.out).write_text(f"Machine: {machine}\n\n" + "\n".join(rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
