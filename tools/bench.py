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


class Backend:
    def __init__(self, py, app_dir):
        self.p = subprocess.Popen([py, "-I", "-m", "limbex.backend", "--app-dir", app_dir], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self.n, self.peak, self.anon = 0, 0, 0
        threading.Thread(target=self._sample, daemon=True).start()
        self.until(lambda m: m.get("event") == "hello")

    def _sample(self):  # shortcut: PSS via /proc, Linux only; on Windows the column reads 0
        while self.p.poll() is None:
            if sys.platform.startswith("linux"):
                pss, anon = tree_pss_kb(self.p.pid)
                self.peak, self.anon = max(self.peak, pss), max(self.anon, anon)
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
    be.peak, be.anon, t = 0, 0, time.time()
    r = fn()
    return r, time.time() - t, f"{be.peak // 1024} | {be.anon // 1024}"


def export(be, scope, out):
    s = SCOPES[scope]
    ents = be.call("catalog.query", kind="identity", filters=s.get("filters", {}))
    sel = [{"kind": e["kind"], "key": e["key"]} for e in ents if "keys" not in s or e["key"] in s["keys"]]
    r = be.job("export.start", selection=sel, options={"container": "folder", "formats": "original"}, out_dir=str(out))
    files = [p for p in Path(out).rglob("*") if p.is_file()]
    return len(sel), r, len(files), sum(p.stat().st_size for p in files)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--scope", default="sinner", choices=SCOPES)
    ap.add_argument("--workers", default="auto")
    ap.add_argument("--budget", default="auto")
    ap.add_argument("--runtime", default="dev")
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = ["| runtime | run | scope | workers | budget MB | wall s | peak PSS MB | peak anon MB | identities | files | MB written | failed |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for rt in a.runtime.split(","):
        py = runtime(rt)
        app_dir = tempfile.mkdtemp(prefix="limbex-bench-")
        try:
            be = Backend(py, app_dir)
            be.call("env.set", game_dir=a.game, cache_dir=a.cache)
            r, wall, pss = measure(be, lambda: be.job("env.rescan"))
            rows.append(f"| {rt} | cold index | — | auto | — | {wall:.1f} | {pss} | {r.get('entities')} | — | — | — |")
            r, wall, pss = measure(be, lambda: be.job("env.rescan"))
            rows.append(f"| {rt} | warm rescan | — | auto | — | {wall:.1f} | {pss} | {r.get('entities')} | — | — | — |")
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
            be.close()
        finally:
            shutil.rmtree(app_dir, ignore_errors=True)
    print("\n".join(rows))
    if a.out:
        Path(a.out).write_text("\n".join(rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
