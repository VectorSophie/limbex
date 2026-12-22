import json
import os
import subprocess
import sys
from pathlib import Path
import time

import pytest


class Backend:
    def __init__(self, app_dir, debug=True):
        env = dict(os.environ, LIMBEX_DEBUG="1" if debug else "")
        self.p = subprocess.Popen([sys.executable, "-m", "limbex.backend", "--app-dir", str(app_dir)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, env=env, cwd=os.path.dirname(os.path.dirname(__file__)), text=True,
                                  encoding="utf-8")
        self.next = 0
        self.hello = self.read()

    def read(self, timeout=20):
        t = time.time()
        line = self.p.stdout.readline()
        assert line, f"backend closed its output after {time.time() - t:.1f}s"
        return json.loads(line)

    def send(self, raw):
        self.p.stdin.write(raw + "\n"); self.p.stdin.flush()

    def call(self, method, **params):
        self.next += 1
        self.send(json.dumps({"v": 1, "id": self.next, "method": method, "params": params}))
        return self.next

    def wait(self, pred, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            m = self.read()
            if pred(m):
                return m
        raise AssertionError("timed out")

    def reply(self, rid):
        return self.wait(lambda m: m.get("id") == rid)

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()


@pytest.fixture
def be(tmp_path):
    b = Backend(tmp_path)
    yield b
    b.close()


def test_hello_first_line(be):
    assert be.hello["event"] == "hello" and be.hello["protocol"] == 1
    # a Windows venv's python.exe is a launcher that runs the real interpreter as its child (not so in packages)
    assert be.hello["pid"] == be.p.pid or sys.platform == "win32" and sys.prefix != sys.base_prefix


def test_unknown_method(be):
    r = be.reply(be.call("nope.nothing"))
    assert r["error"]["code"] == "unknown_method"


def test_bad_json(be):
    be.send("{not json")
    m = be.read()
    assert m["error"]["code"] == "bad_request"
    assert be.reply(be.call("config.get"))["result"] is not None  # still alive


def test_protocol_mismatch(be):
    be.send(json.dumps({"v": 2, "id": 9, "method": "config.get"}))
    assert be.read()["error"]["code"] == "protocol_mismatch"


def test_config_roundtrip(be, tmp_path):
    be.reply(be.call("config.set", values={"png": "balanced", "lang": "kr"}))
    assert be.reply(be.call("config.get"))["result"]["png"] == "balanced"
    assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["lang"] == "kr"


def test_presets(be):
    names = [p["name"] for p in be.reply(be.call("preset.list"))["result"]]
    assert "Slay the Spire 2" in names
    be.reply(be.call("preset.save", name="Mine", options={"container": "zip"}))
    assert any(p["name"] == "Mine" and p["options"]["container"] == "zip" for p in be.reply(be.call("preset.list"))["result"])
    be.reply(be.call("preset.delete", name="Mine"))
    assert "Mine" not in [p["name"] for p in be.reply(be.call("preset.list"))["result"]]


def _started_job(be):
    r = be.reply(be.call("debug.sleep_job", seconds=30))
    job = r["result"]["job"]
    pid = be.wait(lambda m: m.get("event") == "job.log" and m.get("job") == job)["text"]
    return job, int(pid.split()[-1])


def _alive(pid):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packaging"))
    from smoke import alive  # Windows-safe (os.kill(pid, 0) sends CTRL_C_EVENT there)
    return alive(pid)


def test_job_cancel(be):
    job, wpid = _started_job(be)
    t = time.time()
    be.call("job.cancel", job=job)
    done = be.wait(lambda m: m.get("event") == "job.done" and m.get("job") == job, timeout=5)
    assert not done["ok"] and done["error"]["code"] == "cancelled" and time.time() - t < 3
    time.sleep(0.5)
    assert not _alive(wpid)


def test_eof_kills_workers(be):
    job, wpid = _started_job(be)
    be.p.stdin.close()
    be.p.wait(timeout=5)
    time.sleep(0.5)
    assert not _alive(wpid)


def test_a_crashed_backend_takes_its_workers_with_it(be):
    """Hard kill, no stdin EOF handling: workers watch their parent (2026-12-15: 127 scan workers outlived a killed
    backend)."""
    job, wpid = _started_job(be)
    be.p.kill(); be.p.wait(timeout=5)
    deadline = time.time() + 10
    while time.time() < deadline and _alive(wpid):
        time.sleep(0.2)
    assert not _alive(wpid)


def test_export_before_index_is_a_clear_error(be, tmp_path):
    r = be.reply(be.call("export.start", selection=[{"kind": "identity", "key": "10813"}], options={}, out_dir=str(tmp_path / "o")))
    assert r["error"]["code"] == "not_ready" and "index" in r["error"]["message"].lower()


def test_deps_fetch_needs_consent(be):
    r = be.reply(be.call("deps.fetch", consent=False))
    assert r["error"]["code"] == "consent_required" and "Noncommercial" in r["error"]["message"]


def test_deps_pick_rejects_missing_file(be, tmp_path):
    r = be.reply(be.call("deps.pick", path=str(tmp_path / "nope.exe")))
    assert r["error"]["code"] == "not_found"
    r = be.reply(be.call("deps.status"))
    assert set(r["result"]) == {"vgmstream", "converter"}


def test_fresh_app_dir_is_not_indexed(be):
    r = be.reply(be.call("catalog.status"))
    assert r["result"]["indexed"] is False


def test_cache_move_applies_on_restart(tmp_path):
    base, new = tmp_path / "base", tmp_path / "새 캐시"
    b = Backend(base)
    r = b.reply(b.call("cache.move", dir=str(new)))
    assert r["result"]["restart"] is True
    b.close()
    b = Backend(base)
    assert b.reply(b.call("cache.info"))["result"]["dir"] == str(new)
    b.close()


def test_backend_never_runs_programs_from_the_current_folder():
    import os
    from limbex.backend import __main__ as m
    m.harden_env()
    assert os.environ["NoDefaultCurrentDirectoryInExePath"] == "1"


def test_workers_capped_at_61_on_windows(monkeypatch):
    from types import SimpleNamespace as NS
    from limbex.backend import server
    monkeypatch.setattr(server.os, "cpu_count", lambda: 128)
    monkeypatch.setattr(server.sys, "platform", "win32")
    assert server._workers(NS(config={})) == 61 and server._workers(NS(config={"workers": "100"})) == 61
    monkeypatch.setattr(server.sys, "platform", "linux")
    assert server._workers(NS(config={})) == 127


def test_one_budget_covers_backend_frontend_and_previews(tmp_path, monkeypatch):
    import io
    import time
    from limbex.backend import server
    monkeypatch.setattr(server, "PREVIEW_IDLE_S", 0.5)
    s = server.Server(io.StringIO(), tmp_path)
    s.config["memory_mb"] = "6000"; s.apply_budget()
    base = s.budget.free()
    assert base == 6000 - server.BACKEND_MB - server.FRONTEND_MB
    s.previews()
    assert s.budget.free() == base - server.PREVIEW_WORKERS * server.PREVIEW_MB
    time.sleep(2)  # idle: workers shut down and their memory goes back to the budget
    assert s._previews is None and s.budget.free() == base


def test_memory_setting_rebuilds_the_budget(tmp_path):
    import io
    from limbex.backend import server
    s = server.Server(io.StringIO(), tmp_path)
    server.config_set(s, {"memory_mb": "5000"})
    assert s.budget.total == 5000


def test_catalog_status_reports_incomplete_scans_and_memory(tmp_path):
    import io
    from limbex.backend import server
    s = server.Server(io.StringIO(), tmp_path)
    s.catalog.store_scan("/x/__data", (1, 1), [("/x/__data", 0, "ERROR", "MemoryError: ", "")], [], [])
    st = server.catalog_status(s)
    assert st["complete"] is False and st["scan_errors"] == [["/x/__data", "MemoryError: "]]
    assert st["memory"]["budget_mb"] == round(s.budget.total) and st["memory"]["free_mb"] <= s.budget.total


def test_request_lines_reads_whole_lines_until_eof():
    import os, threading
    from limbex.backend.__main__ import request_lines
    r, w = os.pipe()
    f = open(r, "r", encoding="utf-8", closefd=True)

    def feed():
        os.write(w, b'{"a": 1}\n{"b"'); os.write(w, b': "\xec\x9d\xb4"}\n'); os.close(w)
    threading.Thread(target=feed).start()
    assert list(request_lines(f)) == ['{"a": 1}\n', '{"b": "\uc774"}\n']


@pytest.mark.skipif(sys.platform != "win32", reason="Windows: a pending pipe read stalls spawn-started workers")
def test_workers_start_while_the_backend_waits_for_requests():
    """The backend's main thread waits for requests while job threads start worker pools. On Windows a synchronous
    read left pending on the stdin pipe stalled every spawned worker (indexing never started on a real laptop)."""
    import os, subprocess, textwrap
    code = textwrap.dedent("""
        import sys, threading
        from concurrent.futures import ProcessPoolExecutor
        from multiprocessing import get_context
        from limbex.backend.__main__ import request_lines
        if __name__ == "__main__":
            f = open(sys.stdin.fileno(), "r", encoding="utf-8", closefd=False)
            threading.Thread(target=lambda: list(request_lines(f)), daemon=True).start()
            with ProcessPoolExecutor(1, mp_context=get_context("spawn")) as ex:
                print(ex.submit(abs, -7).result(timeout=30), flush=True)
    """)
    p = subprocess.run([sys.executable, "-c", code], stdin=subprocess.PIPE, capture_output=True, text=True, timeout=60,
                       cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert p.stdout.strip() == "7", p.stderr[-1500:]


def test_a_flood_of_thumbnails_does_not_delay_other_requests(tmp_path):
    """The grid asks a thumbnail per visible card; on a cold cache they used to fill every request thread, so the
    inspector's detail/animation for the card the user clicked arrived after cards already searched away."""
    import io, json, time
    from limbex.backend import server
    out = io.StringIO()
    s = server.Server(out, tmp_path)
    s.methods = dict(s.methods, **{"preview.thumb": lambda s, **kw: time.sleep(1.0) or {"file": None},
                                   "entity.detail": lambda s, **kw: {"ok": True}})
    for i in range(40):
        s.handle(json.dumps({"v": 1, "id": i, "method": "preview.thumb", "params": {}}))
    t = time.time()
    s.handle(json.dumps({"v": 1, "id": 99, "method": "entity.detail", "params": {}}))
    while '"id": 99' not in out.getvalue() and time.time() - t < 10:
        time.sleep(0.01)
    assert time.time() - t < 0.5, time.time() - t


def test_busy_laptop_auto_budget_counts_limbex_own_memory_once(tmp_path, monkeypatch):
    """Available memory already excludes the backend and window: their reservations are added on top of 60 % of it,
    so a busy 16 GB laptop (891 MB available) still has its 60 % for work instead of a negative remainder."""
    import io
    from limbex.backend import scheduler, server
    monkeypatch.setattr(scheduler, "available_mb", lambda: 891.0)
    s = server.Server(io.StringIO(), tmp_path)
    assert abs(s.budget.free() - 534.6) < 1


def test_heavy_jobs_release_idle_previews_and_recheck_memory(tmp_path, monkeypatch):
    import io
    from limbex.backend import scheduler, server
    free = {"mb": 2000.0}
    monkeypatch.setattr(scheduler, "available_mb", lambda: free["mb"])
    s = server.Server(io.StringIO(), tmp_path)
    s.previews(); s.preview_used = 0  # warm, idle
    free["mb"] = 5000.0
    s.prepare_heavy()
    assert s._previews is None and "previews" not in s.budget.held
    assert abs(s.budget.free() - 3000.0) < 1  # re-read: 60 % of what's available now


def test_windows_stdin_poll_is_quick_while_the_window_is_talking():
    """Windows reads stdin by polling (a pending read stalls worker start-up). The poll delay was a fixed 20 ms on
    every request; now 2 ms for a few seconds after any input, 10 ms when idle."""
    from limbex.backend.__main__ import _poll_delay
    assert _poll_delay(0.0) <= 0.002 and _poll_delay(2.9) <= 0.002
    assert 0.002 < _poll_delay(10.0) <= 0.01


def test_a_damaged_catalog_is_set_aside_and_rebuilt_not_a_hang(tmp_path):
    """A malformed catalog (a stale write-ahead log beside a copied database, a disk error) used to fail every request:
    the window sat on "Finding Limbus Company..." for good. It's a cache: keep the damaged file aside, start a fresh one."""
    import io
    from limbex.backend import server
    (tmp_path / "catalog.sqlite").write_bytes(b"SQLite format 3\x00" + b"\xff" * 4000)
    s = server.Server(io.StringIO(), tmp_path)
    assert s.catalog.counts()["entities"] == {}
    assert list(tmp_path.glob("catalog.sqlite.damaged-*"))


def test_a_preview_worker_that_grew_past_its_share_is_recycled(tmp_path, monkeypatch):
    """Windows keeps a worker's freed heap: preview workers reached 2.5 GB each (budgeted 900 MB) and pushed a laptop to
    0.2 GB available. Each task reports the worker's memory; past 1.5x its share the pool is replaced."""
    import io
    from concurrent.futures import ThreadPoolExecutor
    from limbex import preview
    from limbex.backend import server
    s = server.Server(io.StringIO(), tmp_path)
    pools = []

    def fake_pool():
        p = ThreadPoolExecutor(1); pools.append(p); s._previews = p
        return p
    monkeypatch.setattr(s, "previews", lambda: s._previews or fake_pool())
    monkeypatch.setattr(preview, "worker_mb", lambda: 3000)
    assert s.run_preview(lambda x: x * 2, 21) == 42
    assert s._previews is None  # dropped: the next request starts a fresh worker
    monkeypatch.setattr(preview, "worker_mb", lambda: 300)
    assert s.run_preview(lambda x: x + 1, 1) == 2 and s._previews is not None


def test_recycling_waits_until_no_other_preview_runs(tmp_path, monkeypatch):
    """Recycling the pool kills every worker: done while another preview ran, that one was retried from scratch (on a
    laptop, recycles every 15 s made previews and tab switches take seconds). It now waits until the pool is idle."""
    import io, threading, time
    from concurrent.futures import ThreadPoolExecutor
    from limbex import preview
    from limbex.backend import server
    s = server.Server(io.StringIO(), tmp_path)
    monkeypatch.setattr(s, "previews", lambda: s._previews or setattr(s, "_previews", ThreadPoolExecutor(2)) or s._previews)
    monkeypatch.setattr(preview, "worker_mb", lambda: 3000)
    gate = threading.Event()
    slow = threading.Thread(target=lambda: s.run_preview(lambda: gate.wait(5) and "slow")); slow.start(); time.sleep(0.1)
    assert s.run_preview(lambda: "fast") == "fast"
    assert s._previews is not None  # another preview still running: not now
    gate.set(); slow.join(5)
    assert s._previews is None      # the last one out recycles


def test_a_locked_catalog_never_fails_a_preview(tmp_path, monkeypatch):
    """A rebuild publishing for longer than SQLite's wait made preview cache writes raise 'database is locked': the
    preview was built, the request failed anyway. Cache writes are best effort."""
    import sqlite3
    from limbex import catalog
    cat = catalog.Catalog(tmp_path / "c.sqlite")
    def locked(*a, **k):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(cat, "_sig", lambda b: "x")
    real = cat.db
    class DB:
        def __getattr__(self, n): return getattr(real, n)
        def execute(self, *a, **k): return locked() if "INSERT OR REPLACE INTO preview" in a[0] else real.execute(*a, **k)
        def __enter__(self): return real.__enter__()
        def __exit__(self, *a): return real.__exit__(*a)
    cat.db = DB()
    cat.preview_put("k", "a", "thumb@1", str(tmp_path / "x.png"), [])  # no exception
