"""No limbex worker outlives the process that started it, and none dies while that process lives."""
import os
import re
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHILD = textwrap.dedent("""
    import os, sys, threading, time
    sys.path.insert(0, %r)
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    from limbex.backend.lifetime import worker_init

    def pid():
        return os.getpid()

    if __name__ == "__main__":
        ex = ProcessPoolExecutor(2, mp_context=get_context("spawn"), initializer=worker_init)
        if sys.argv[1] == "thread":  # workers spawned by a thread that then ends (a finished job thread)
            t = threading.Thread(target=lambda: ex.submit(pid).result()); t.start(); t.join(); time.sleep(1.5)
            print("ok", ex.submit(pid).result(timeout=20), flush=True)
        else:
            print(" ".join(map(str, sorted({ex.submit(pid).result() for _ in range(16)}))), flush=True)
            time.sleep(120)
""") % str(ROOT)


def _alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a zombie isn't alive
        return Path(f"/proc/{pid}/stat").read_text().split(")")[-1].split()[0] != "Z"
    except OSError:
        return True


def test_workers_survive_the_thread_that_spawned_them(tmp_path):
    (tmp_path / "c.py").write_text(CHILD)
    r = subprocess.run([sys.executable, str(tmp_path / "c.py"), "thread"], capture_output=True, text=True, timeout=60)
    assert r.stdout.startswith("ok"), r.stderr[-1500:]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX kill; Windows uses the parent handle (and the GUI's Job Object)")
def test_workers_die_when_their_parent_is_killed(tmp_path):
    (tmp_path / "c.py").write_text(CHILD)
    p = subprocess.Popen([sys.executable, str(tmp_path / "c.py"), "kill"], stdout=subprocess.PIPE, text=True)
    workers = [int(x) for x in p.stdout.readline().split()]
    assert workers and all(_alive(w) for w in workers)
    os.kill(p.pid, signal.SIGKILL); p.wait()
    deadline = time.time() + 10
    while time.time() < deadline and any(_alive(w) for w in workers):
        time.sleep(0.2)
    left = [w for w in workers if _alive(w)]
    for w in left:
        os.kill(w, signal.SIGKILL)
    assert not left


def test_every_process_pool_starts_its_workers_through_worker_init():
    """Pools without it outlived a killed backend (127 orphaned scan workers on 2026-12-15)."""
    bad = []
    for f in (ROOT / "limbex").rglob("*.py"):
        src = f.read_text(encoding="utf-8")
        for m in re.finditer(r"\b(?:ProcessPoolExecutor|Pool)\((?:[^()]|\([^()]*\))*\)", src):
            if "worker_init" not in m[0] and "executor or" not in src[max(0, m.start() - 40):m.start()]:
                bad.append(f"{f.relative_to(ROOT)}: {m[0][:80]}")
    assert not bad, bad
