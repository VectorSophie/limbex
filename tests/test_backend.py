import json
import os
import subprocess
import sys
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
    assert be.hello["event"] == "hello" and be.hello["protocol"] == 1 and be.hello["pid"] == be.p.pid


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
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a zombie is dead for our purposes
        return open(f"/proc/{pid}/stat").read().split()[2] != "Z"
    except OSError:
        return True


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
