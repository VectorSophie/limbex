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


def test_giant_runs_alone(monkeypatch):
    reset()
    monkeypatch.setattr(scheduler, "available_mb", lambda: 64000)  # the machine has room, the budget doesn't
    warned = []
    res = sched(8000).run([job("a", 10), job("giant", 400), job("b", 10), job("c", 10)], None, lambda: False,
                          warn=lambda j, m: warned.append((j.unit, m)))
    assert all(r.ok for r in res) and not LIVE["giant_shared"]
    assert [u for u, _ in warned] == ["giant"] and "budget" in warned[0][1]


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


def test_estimate_counts_dependency_bundles():
    # Hanafuda 10813: 19 MB bundle + a 160.5 MB dependency peaked at 2,477 MB; the bundle alone estimated 645
    assert scheduler.estimate_mb(19e6) < 700
    assert 2300 < scheduler.estimate_mb(19e6, 160.5e6) < 2700


def test_admission_uses_dependency_bytes():
    reset()
    jobs = [Job(f"j{i}", f"j{i}", 10, "test_scheduler:work", {"mb": scheduler.estimate_mb(10, 200e6), "name": f"j{i}"}, 200e6)
            for i in range(6)]
    res = sched(8000).run(jobs, None, lambda: False)
    assert all(r.ok for r in res) and LIVE["max"] <= 8000


def _leaves_a_cycle(box):
    import weakref

    class Node:
        pass
    a, b = Node(), Node()
    a.b, b.a = b, a  # like UnityPy's Environment <-> files: freed only by the cycle collector
    box.append(weakref.ref(a))


def test_invoke_frees_cycles_after_each_unit():
    import gc
    box = []
    gc.disable()
    try:
        scheduler.invoke("test_scheduler:_leaves_a_cycle", {"box": box})
        assert box[0]() is None
    finally:
        gc.enable()



def test_unit_bigger_than_budget_and_free_memory_fails_with_a_reason(monkeypatch):
    reset()
    monkeypatch.setattr(scheduler, "available_mb", lambda: 3000)
    res = {r.job.unit: r for r in sched(8000).run([job("giant", 400), job("a", 10)], None, lambda: False)}
    assert res["a"].ok and not res["giant"].ok
    assert "about 11" in res["giant"].error and "free" in res["giant"].error  # needs ~11.7 GB, says so
    assert res["giant"].attempts == 0 and LIVE["max"] < 3000                   # never started


def test_schedulers_share_one_budget():
    reset()
    b = scheduler.Budget(3000)
    outs = []
    ts = [threading.Thread(target=lambda k=k: outs.append(sched(b).run([job(f"{k}{i}", 50) for i in range(12)], None, lambda: False)))
          for k in "xyz"]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert all(r.ok for o in outs for r in o) and LIVE["max"] <= 3000 and b.free() == 3000


def test_reservations_by_others_count():
    reset()
    b = scheduler.Budget(3000)
    b.force("previews", 2000)
    sched(b).run([job(f"j{i}", 20) for i in range(10)], None, lambda: False)
    assert LIVE["max"] <= 1000


def test_explicit_estimate_and_streamed_results():
    reset()
    j = Job("s", "s", 10**9, "test_scheduler:work", {"mb": 300, "name": "s"}, mb=300)
    got = []
    res = sched(1000).run([j], None, lambda: False, on_result=got.append)
    assert res[0].ok and got == res  # 1 GB bundle, but its own estimate (300 MB) fits: not a giant


def test_long_held_reservations_do_not_deadlock(monkeypatch):
    reset()
    monkeypatch.setattr(scheduler, "available_mb", lambda: 64000)
    b = scheduler.Budget(3000)
    b.force("previews", 2500)  # held for the whole run
    t = time.time()
    res = sched(b).run([job("j", 20)], None, lambda: False)  # ~675 MB: fits the total, not what's left
    assert res[0].ok and time.time() - t < 10


def test_scheduler_level_warn_is_used(monkeypatch):
    reset()
    monkeypatch.setattr(scheduler, "available_mb", lambda: 64000)
    s = sched(8000); got = []
    s.warn = lambda j, m: got.append(j.unit)
    s.run([job("giant", 400)], None, lambda: False)
    assert got == ["giant"]


def test_available_memory_respects_a_cgroup_limit(tmp_path):
    (tmp_path / "proc").mkdir(); (tmp_path / "proc" / "cgroup").write_text("0::/user.slice/limbex.scope\n")
    cg = tmp_path / "cg" / "user.slice" / "limbex.scope"; cg.mkdir(parents=True)
    (cg / "memory.max").write_text(str(8 * 2**30) + "\n"); (cg / "memory.current").write_text(str(2 * 2**30) + "\n")
    assert scheduler._cgroup_free_mb(str(tmp_path / "cg"), str(tmp_path / "proc" / "cgroup")) == 6 * 1024
    (cg / "memory.max").write_text("max\n")
    assert scheduler._cgroup_free_mb(str(tmp_path / "cg"), str(tmp_path / "proc" / "cgroup")) is None


def test_cancel_and_failures_give_back_every_reservation_while_others_run():
    """Browsing (a held preview reservation), a scan and an export share one budget: cancelling the export and an
    out-of-memory unit both return what they reserved, and the next operation starts normally."""
    reset()
    b = scheduler.Budget(4000)
    b.force("previews", 900)
    started, outs = [], {}
    scan = threading.Thread(target=lambda: outs.__setitem__("scan", sched(b).run([job(f"s{i}", 30) for i in range(20)], None, lambda: False)))
    export = threading.Thread(target=lambda: outs.__setitem__("export", sched(b).run(
        [job("oom", 30, fail=2)] + [job(f"e{i}", 30) for i in range(30)], lambda d, t: started.append(d), lambda: len(started) >= 5)))
    scan.start(); export.start(); scan.join(); export.join()
    assert all(r.ok for r in outs["scan"]) and len(outs["export"]) < 31
    assert b.free() == 4000 - 900 and set(b.held) == {"previews"}, b.held
    again = sched(b).run([job(f"n{i}", 30) for i in range(5)], None, lambda: False)
    assert all(r.ok for r in again) and b.free() == 3100
    b.give("previews")
    assert b.free() == 4000


def test_waiting_behind_busy_work_is_not_starvation(monkeypatch):
    """Other runs that keep starting and finishing units are progress: the waiting run queues behind them instead of
    pushing its unit through alone past the budget (seen on a busy Windows laptop: that unit then failed for memory)."""
    reset()
    monkeypatch.setattr(scheduler, "STARVE_S", 0.3)
    monkeypatch.setattr(scheduler, "available_mb", lambda: 64000)
    b = scheduler.Budget(3000)
    stop = time.time() + 1.0

    def churn():  # another run's units: a new reservation every 50 ms, always leaving too little room
        k = 0
        while time.time() < stop:
            b.force(f"other:{k}", 2500); b.give(f"other:{k - 1}"); k += 1; time.sleep(0.05)
        b.give(f"other:{k - 1}")
    th = threading.Thread(target=churn); th.start()
    t = time.time()
    res = sched(b).run([job("j", 20)], None, lambda: False)  # ~675 MB: only fits once the others are done
    took = time.time() - t
    th.join()
    assert res[0].ok and took >= 0.9, took


def test_auto_budget_follows_available_memory_without_a_floor(monkeypatch):
    """A busy 16 GB laptop with 891 MB available gets a budget from what's available, never more."""
    monkeypatch.setattr(scheduler, "available_mb", lambda: 891.0)
    assert abs(scheduler.default_budget() - 534.6) < 0.1
    assert scheduler.default_budget("6000") == 6000  # the explicit override is used as given


def test_a_run_pauses_and_says_so_when_memory_is_short_then_resumes(monkeypatch):
    """Nothing fits and the machine can't take the smallest unit: wait with a reason, start nothing, go on once memory
    frees (not crawling one forced unit at a time, not oversubscribing)."""
    reset()
    monkeypatch.setattr(scheduler, "STARVE_S", 0.1)
    free = {"mb": 500.0}
    monkeypatch.setattr(scheduler, "available_mb", lambda: free["mb"])
    said, started = [], []
    s = sched(scheduler.Budget(400))

    def waiting(need, have):
        said.append((need, have))
        if len(said) == 3:
            free["mb"] = 64000.0  # the user closed something
    orig = scheduler.invoke
    monkeypatch.setattr(scheduler, "invoke", lambda fn, args: (started.append(free["mb"]), orig(fn, args))[1])
    res = s.run([job("j", 20)], None, lambda: False, waiting=waiting)  # needs ~675 MB
    assert res[0].ok
    assert said[0][0] > said[0][1] == 500.0 and said[-1] == (None, None)  # a reason first, "resumed" last
    assert started and min(started) == 64000.0  # never started while memory was short


def test_waiting_refreshes_an_auto_budget_before_anything_else(monkeypatch):
    reset()
    monkeypatch.setattr(scheduler, "STARVE_S", 0.1)
    monkeypatch.setattr(scheduler, "available_mb", lambda: 64000.0)
    b = scheduler.Budget(400)
    s = sched(b)
    s.refresh = lambda: setattr(b, "total", 3000.0)  # what the backend does for an auto budget
    got = []
    s.warn = lambda j, m: got.append(m)
    res = s.run([job("j", 20)], None, lambda: False)
    assert res[0].ok and not got  # admitted normally after the refresh, not forced through alone


def test_cancel_while_paused_for_memory(monkeypatch):
    reset()
    monkeypatch.setattr(scheduler, "STARVE_S", 0.05)
    monkeypatch.setattr(scheduler, "available_mb", lambda: 100.0)
    stop = {"x": False}
    res = sched(scheduler.Budget(400)).run([job("j", 20)], None, lambda: stop["x"], waiting=lambda n, h: stop.update(x=True))
    assert not res or not res[0].ok


def test_available_memory_can_be_faked_for_trying_the_low_memory_path(monkeypatch):
    monkeypatch.setenv("LIMBEX_DEBUG_AVAILABLE_MB", "100")
    assert scheduler.available_mb() == 100.0


STARTS = []


def work_seq(mb, name=""):
    with LOCK:
        LIVE["n"] += 1
        STARTS.append(LIVE["n"])
    try:
        time.sleep(0.05)
        return name
    finally:
        with LOCK:
            LIVE["n"] -= 1


def test_estimates_correct_themselves_from_what_units_really_used(monkeypatch):
    """On Windows exports used more than estimated and overran a busy laptop. Units report their peak; the scheduler
    raises its estimates by the worst ratio seen, so later units are admitted by what they really take."""
    reset(); STARTS.clear()
    real = scheduler.invoke_measured
    monkeypatch.setattr(scheduler, "invoke_measured", lambda fn, args: (real(fn, args)[0], args["mb"] * 2.0))  # twice the estimate
    est = scheduler.estimate_mb(int(100e6))
    s = sched(3 * est + 10, workers=8)
    s.run([Job(f"j{i}", f"j{i}", int(100e6), "test_scheduler:work_seq", {"mb": est, "name": f"j{i}"}) for i in range(9)])
    assert s.factor >= 1.9
    assert max(STARTS[:3]) == 3 and max(STARTS[4:]) == 1  # three fitted by the estimate; one, once it was corrected


def test_a_workers_own_baseline_is_not_counted_against_a_unit():
    """worker_mb is the whole process (Python and UnityPy: ~200 MB); a small unit must not look 2x over its estimate."""
    v, used = scheduler.invoke_measured("test_scheduler:work_seq", {"mb": 98, "name": "x"})
    assert v == "x" and used < 200
