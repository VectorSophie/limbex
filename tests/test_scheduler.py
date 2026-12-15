import threading
import time
from concurrent.futures import ThreadPoolExecutor

from limbex.backend import scheduler
from limbex.kinds import Job

LOCK = threading.Lock()
LIVE = {"sum": 0.0, "max": 0.0, "n": 0, "giant_shared": False}
FAILS = {}


def reset():
    LIVE.update(sum=0.0, max=0.0, n=0, giant_shared=False)
    FAILS.clear()


def work(mb, name="", fail=0):
    with LOCK:
        LIVE["sum"] += mb; LIVE["n"] += 1
        LIVE["max"] = max(LIVE["max"], LIVE["sum"])
        if name == "giant" and LIVE["n"] > 1:
            LIVE["giant_shared"] = True
    try:
        time.sleep(0.03)
        with LOCK:
            if name == "giant" and LIVE["n"] > 1:
                LIVE["giant_shared"] = True
            FAILS[name] = FAILS.get(name, 0) + 1
            if FAILS[name] <= fail:
                raise MemoryError("boom")
        return name
    finally:
        with LOCK:
            LIVE["sum"] -= mb; LIVE["n"] -= 1


def job(name, bundle_mb, fail=0):
    b = int(bundle_mb * 1e6)
    return Job(name, name, b, "test_scheduler:work", {"mb": scheduler.estimate_mb(b), "name": name, "fail": fail})


def sched(budget, workers=8):
    return scheduler.Scheduler(workers, budget, {}, executor=lambda n: ThreadPoolExecutor(n))


def test_estimate():
    assert abs(scheduler.estimate_mb(327e6) - 9578) < 1


def test_admission_never_exceeds_budget():
    reset()
    res = sched(8000).run([job(f"j{i}", 100) for i in range(20)], None, lambda: False)
    assert all(r.ok for r in res) and len(res) == 20
    assert LIVE["max"] <= 8000


def test_giant_runs_alone():
    reset()
    res = sched(8000).run([job("a", 10), job("giant", 400), job("b", 10), job("c", 10)], None, lambda: False)
    assert all(r.ok for r in res) and not LIVE["giant_shared"]


def test_retry_once_alone_then_fail():
    reset()
    res = {r.job.unit: r for r in sched(8000).run([job("bad", 10, fail=2), job("ok1", 10), job("ok2", 10)], None, lambda: False)}
    assert not res["bad"].ok and res["bad"].attempts == 2 and "MemoryError" in res["bad"].error
    assert res["ok1"].ok and res["ok2"].ok


def test_retry_succeeds_second_time():
    reset()
    (r,) = sched(8000).run([job("flaky", 10, fail=1)], None, lambda: False)
    assert r.ok and r.attempts == 2 and r.value == "flaky"


def test_cancel_stops_admission():
    reset()
    started = []
    res = sched(8000, workers=1).run([job(f"j{i}", 10) for i in range(10)], lambda d, t: started.append(d), lambda: len(started) >= 2)
    assert sum(r.ok for r in res) <= 3 and len(res) <= 3


def test_progress_counts_units():
    reset()
    seen = []
    sched(8000).run([job(f"j{i}", 10) for i in range(5)], lambda d, t: seen.append((d, t)), lambda: False)
    assert seen[-1] == (5, 5)


def die_or_ok(name, marker):
    import os
    if name == "dies" and not os.path.exists(marker):
        open(marker, "w").close()
        os._exit(9)  # like the OS killing a worker that ran out of memory
    return name


def test_crashed_worker_pool_rebuilt(tmp_path):
    m = str(tmp_path / "died-once")
    jobs = [Job(n, n, 1000, "test_scheduler:die_or_ok", {"name": n, "marker": m}) for n in ("dies", "a", "b")]
    res = {r.job.unit: r for r in scheduler.Scheduler(2, 8000, {}).run(jobs, None, lambda: False)}
    assert all(r.ok for r in res.values()) and res["dies"].attempts == 2


def test_kill_workers_after_pool_shut_down():
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    from limbex.backend.jobs import Job
    ex = ProcessPoolExecutor(1, mp_context=get_context("spawn"))
    ex.submit(int, "1").result()
    ex.shutdown(wait=True)  # Python sets ex._processes = None here
    j = Job(None, "j1")
    j.pools.append(ex)
    j.kill_workers()  # must not raise
