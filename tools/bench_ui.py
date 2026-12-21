"""Interactive latency of the backend, driven the way the window drives it (JSON lines over stdin/stdout).

  python tools/bench_ui.py --app-dir DIR [--cold-previews] [--runtime PATH] [--rescan] [--out results.json]

Works on a COPY of DIR's catalog (DIR is never written): warm = previews cached as they are in DIR, --cold-previews =
the preview cache emptied. Reports median / p95 / max milliseconds and reply sizes per interaction. Bulk throughput
(indexing, export) is tools/bench.py.
"""
import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Backend:
    def __init__(self, py, app_dir, packaged=False):
        self.t0 = time.perf_counter()
        env = dict(os.environ) if packaged else dict(os.environ, PYTHONPATH=str(ROOT))  # packaged: the runtime's own limbex
        self.p = subprocess.Popen([py, "-m", "limbex.backend", "--app-dir", str(app_dir)], cwd=app_dir if packaged else ROOT,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        self.n, self.waiting, self.events, self.lock = 0, {}, [], threading.Lock()
        self.hello = threading.Event()
        threading.Thread(target=self._read, daemon=True).start()
        self.hello.wait(120)
        self.t_hello = time.perf_counter() - self.t0

    def _read(self):
        for raw in self.p.stdout:
            m = json.loads(raw)
            if m.get("event") == "hello":
                self.hello.set()
            if "event" in m:
                self.events.append((time.perf_counter(), m))
                continue
            with self.lock:
                w = self.waiting.pop(m.get("id"), None)
            if w:
                w.append((time.perf_counter(), m, len(raw)))
                w[0].set()

    def call(self, method, timeout=600, **params):
        with self.lock:
            self.n += 1
            rid, w = self.n, [threading.Event()]
            self.waiting[rid] = w
        t = time.perf_counter()
        self.p.stdin.write((json.dumps({"v": 1, "id": rid, "method": method, "params": params}) + "\n").encode())
        self.p.stdin.flush()
        if not w[0].wait(timeout):
            raise TimeoutError(method)
        t1, m, size = w[1]
        if "error" in m:
            raise RuntimeError(f"{method}: {m['error']}")
        return m["result"], (t1 - t) * 1000, size

    def wait_job(self, job, timeout=3600):
        end = time.time() + timeout
        while time.time() < end:
            for _, e in self.events:
                if e.get("event") == "job.done" and e.get("job") == job:
                    return e
            time.sleep(0.05)
        raise TimeoutError(job)

    def close(self):
        try:
            self.call("shutdown", timeout=10)
        except Exception:
            pass
        self.p.kill()


def stats(ms):
    ms = sorted(ms)
    return {"n": len(ms), "median": round(statistics.median(ms), 1), "p95": round(ms[min(len(ms) - 1, int(len(ms) * .95))], 1),
            "max": round(ms[-1], 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-dir", required=True)
    ap.add_argument("--runtime", default=sys.executable)
    ap.add_argument("--cold-previews", action="store_true")
    ap.add_argument("--rescan", action="store_true", help="also time a nothing-changed rescan and queries during it")
    ap.add_argument("--export", action="store_true", help="measure while an export of every identity runs")
    ap.add_argument("--packaged", action="store_true", help="--runtime is a package's python: use the limbex installed there")
    ap.add_argument("--out")
    a = ap.parse_args()
    src = Path(a.app_dir)
    work = Path(tempfile.mkdtemp(prefix="limbex-bench-ui-"))
    for f in ("catalog.sqlite", "catalog.sqlite-wal", "catalog.sqlite-shm", "config.json"):  # the log too: it may hold recent commits
        if (src / f).exists():
            shutil.copy2(src / f, work / f)
    if (src / "skin").exists():
        shutil.copytree(src / "skin", work / "skin")  # (a symlink needs admin rights on Windows)
    if a.cold_previews:
        import sqlite3
        with sqlite3.connect(work / "catalog.sqlite") as db:
            db.execute("DELETE FROM preview")
    R, res = {}, {}

    def rec(name, ms, size=None):
        R.setdefault(name, {"ms": [], "bytes": []})["ms"].append(ms)
        if size is not None:
            R[name]["bytes"].append(size)

    b = Backend(a.runtime, work, a.packaged)
    rec("launch_to_hello", b.t_hello * 1000)
    try:
        for m in ("config.get", "env.detect", "catalog.status"):
            r, ms, sz = b.call(m)
            rec(m, ms, sz)
        r, ms, sz = b.call("catalog.kinds")
        rec("catalog.kinds", ms, sz)
        kinds = [k["kind"] for k in r]
        facet0 = {k["kind"]: k["facets"][0] for k in r if k["facets"]}
        rec("startup_to_first_query", (time.perf_counter() - b.t0) * 1000)
        export_job = None
        if a.export:  # a heavy export running the whole time
            out = work / "export-out"
            r, _, _ = b.call("export.start", selection=[{"kind": "identity", "key": x["key"]} for x in b.call("catalog.query", kind="identity")[0]],
                             options={"formats": "original"}, out_dir=str(out))
            export_job = r["job"]; time.sleep(3)
        for rep in range(3):
            for k in kinds:
                q, ms, sz = b.call("catalog.query", kind=k)
                rec(f"query/{k}", ms, sz)
                res[k] = q
        for k in kinds:
            f = facet0.get(k)
            if f and f["values"]:
                for v in f["values"][:5]:
                    _, ms, sz = b.call("catalog.query", kind=k, filters={f["facet"]: [v["value"]]})
                    rec("query_filtered", ms, sz)
            for term in ("a", "don", "돈", "ドン"):
                _, ms, sz = b.call("catalog.query", kind=k, search=term)
                rec("query_search", ms, sz)
        for k in kinds:
            for e in res[k][:15]:
                _, ms, sz = b.call("entity.detail", kind=k, key=e["key"])
                rec(f"detail/{k}", ms, sz)
        for k in kinds:
            for e in res[k][:24]:
                _, ms, _ = b.call("preview.thumb", kind=k, key=e["key"])
                rec(f"thumb/{k}", ms)
        for k in ("identity", "ego", "enemy", "npc", "story"):
            for e in res.get(k, [])[:6]:
                try:
                    _, ms, sz = b.call("preview.anim", kind=k, key=e["key"])
                    rec(f"anim/{k}", ms, sz)
                except RuntimeError as err:
                    print("anim", k, e["key"], err, file=sys.stderr)
        if export_job:
            done = any(e.get("event") == "job.done" and e.get("job") == export_job for _, e in b.events)
            rec("export_still_running_at_end", 1 if not done else 0)
            b.call("job.cancel", job=export_job)
        if a.rescan:
            t = time.perf_counter()
            r, _, _ = b.call("env.rescan")
            during = []
            while not any(e.get("event") == "job.done" and e.get("job") == r["job"] for _, e in b.events):
                _, ms, _ = b.call("catalog.query", kind="identity")
                during.append(ms)
                time.sleep(0.2)
            rec("rescan_nothing_changed", (time.perf_counter() - t) * 1000)
            for ms in during:
                rec("query_during_rescan", ms)
    finally:
        b.close()
        shutil.rmtree(work, ignore_errors=True)
    out = {k: dict(stats(v["ms"]), **({"kb": round(max(v["bytes"]) / 1024)} if v["bytes"] else {})) for k, v in R.items()}
    for k, v in out.items():
        print(f"{k:32} n={v['n']:3} median={v['median']:8.1f} p95={v['p95']:8.1f} max={v['max']:8.1f}" + (f"  {v['kb']} KB" if "kb" in v else ""))
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
