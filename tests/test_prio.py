import threading
import time

import pytest

from limbex.backend.prio import PreviewQueue, Superseded


def test_selection_jumps_queued_thumbnails_and_newest_thumbnails_go_first():
    order, gate = [], threading.Event()

    def run(fn, *a):
        if a[0] == "block":
            gate.wait(5)
        order.append(a[0])
        return a[0]
    q = PreviewQueue(1, run)
    ts = [threading.Thread(target=q.run, args=(None, "block"), kwargs={"lane": "thumb"})]
    ts[0].start(); time.sleep(0.05)  # the only worker is busy
    for k in ("t1", "t2", "t3"):
        ts.append(threading.Thread(target=q.run, args=(None, k), kwargs={"lane": "thumb"})); ts[-1].start(); time.sleep(0.02)
    ts.append(threading.Thread(target=q.run, args=(None, "sel"), kwargs={"lane": "select"})); ts[-1].start(); time.sleep(0.02)
    gate.set()
    for t in ts:
        t.join(5)
    assert order == ["block", "sel", "t3", "t2", "t1"]


def test_a_newer_selection_supersedes_a_queued_one():
    gate, got = threading.Event(), {}

    def run(fn, *a):
        if a[0] == "block":
            gate.wait(5)
        return a[0]
    q = PreviewQueue(1, run)

    def go(k, lane):
        try:
            got[k] = q.run(None, k, lane=lane)
        except Superseded:
            got[k] = "superseded"
    ts = [threading.Thread(target=go, args=("block", "thumb"))]; ts[0].start(); time.sleep(0.05)
    for k in ("a", "b"):
        ts.append(threading.Thread(target=go, args=(k, "select"))); ts[-1].start(); time.sleep(0.02)
    gate.set()
    for t in ts:
        t.join(5)
    assert got == {"block": "block", "a": "superseded", "b": "b"}


def test_errors_reach_the_caller():
    def run(fn, *a):
        raise ValueError("bad")
    with pytest.raises(ValueError):
        PreviewQueue(1, run).run(None, "x", lane="thumb")


def test_identical_requests_in_flight_share_one_build():
    gate, runs = threading.Event(), []

    def run(fn, *a):
        runs.append(a); gate.wait(5)
        return a[0]
    q = PreviewQueue(2, run)
    got = []
    ts = [threading.Thread(target=lambda: got.append(q.run(None, "same", lane="thumb", key=("t", "same")))) for _ in range(3)]
    for t in ts:
        t.start()
    time.sleep(0.1); gate.set()
    for t in ts:
        t.join(5)
    assert got == ["same"] * 3 and len(runs) == 1


def test_thumbnails_the_window_no_longer_wants_are_dropped_before_they_start():
    gate, ran = threading.Event(), []

    def run(fn, *a):
        if a[0] == "block":
            gate.wait(5)
        ran.append(a[0])
        return a[0]
    q = PreviewQueue(1, run)
    out = {}

    def go(k):
        try:
            out[k] = q.run(None, k, lane="thumb", key=("t", k))
        except Superseded:
            out[k] = "dropped"
    ts = [threading.Thread(target=go, args=(k,)) for k in ("block", "a", "b", "c")]
    ts[0].start(); time.sleep(0.05)
    for t in ts[1:]:
        t.start(); time.sleep(0.02)
    q.focus({("t", "c")})  # the window scrolled: only c is still wanted
    gate.set()
    for t in ts:
        t.join(5)
    assert out == {"block": "block", "a": "dropped", "b": "dropped", "c": "c"} and "a" not in ran


def test_with_little_memory_available_only_one_preview_runs_at_a_time(monkeypatch):
    """Previews follow memory like exports: under 2.5 GB available the second worker waits (two large builds side by
    side pushed a laptop in use to 0.2 GB available)."""
    from limbex.backend import prio
    monkeypatch.setattr(prio, "available_mb", lambda: 2450)  # under 2.5 GB: one at a time; small enough not to defer
    running, peak, lock = [0], [0], threading.Lock()

    def run(fn, *a):
        with lock:
            running[0] += 1; peak[0] = max(peak[0], running[0])
        time.sleep(0.15)
        with lock:
            running[0] -= 1
        return a[0]
    q = PreviewQueue(2, run)
    ts = [threading.Thread(target=q.run, args=(None, k), kwargs={"lane": "thumb", "mb": 300}) for k in "abc"]
    for t in ts:
        t.start()
    for t in ts:
        t.join(5)
    assert peak[0] == 1
    monkeypatch.setattr(prio, "available_mb", lambda: 8000)
    peak[0] = 0
    ts = [threading.Thread(target=q.run, args=(None, k), kwargs={"lane": "thumb"}) for k in "def"]
    for t in ts:
        t.start()
    for t in ts:
        t.join(5)
    assert peak[0] == 2


def test_a_second_preview_starts_only_if_available_memory_covers_both_estimates(monkeypatch):
    """Admission like the export scheduler's: each preview carries an estimate (from its bundles); a second one runs
    alongside only if available memory covers what's running plus it. One can always run."""
    from limbex.backend import prio
    monkeypatch.setattr(prio, "available_mb", lambda: 4000)  # plenty for small previews, not for two big ones
    running, peak, lock = [0], [0], threading.Lock()

    def run(fn, *a):
        with lock:
            running[0] += 1; peak[0] = max(peak[0], running[0])
        time.sleep(0.15)
        with lock:
            running[0] -= 1
        return a[0]
    q = PreviewQueue(2, run)
    big = [threading.Thread(target=q.run, args=(None, k), kwargs={"lane": "thumb", "mb": 2500}) for k in "ab"]
    for t in big:
        t.start()
    for t in big:
        t.join(5)
    assert peak[0] == 1
    peak[0] = 0
    small = [threading.Thread(target=q.run, args=(None, k), kwargs={"lane": "thumb", "mb": 600}) for k in "cd"]
    for t in small:
        t.start()
    for t in small:
        t.join(5)
    assert peak[0] == 2


def test_a_thumbnail_too_big_for_available_memory_is_deferred_not_run(monkeypatch):
    """With about 5 GB available a single NPC thumbnail (its RPG bundle: up to 4 GB) pushed a laptop under 1 GB.
    Thumbnails whose estimate doesn't fit (with headroom) are answered 'deferred'; a clicked preview still runs."""
    from limbex.backend import prio
    monkeypatch.setattr(prio, "available_mb", lambda: 5000)
    ran = []
    q = PreviewQueue(1, lambda fn, *a: ran.append(a[0]) or a[0])
    with pytest.raises(prio.Deferred):
        q.run(None, "npc-thumb", lane="thumb", mb=5300)
    assert q.run(None, "npc-click", lane="select", mb=5300) == "npc-click"
    assert q.run(None, "ego-thumb", lane="thumb", mb=900) == "ego-thumb"
    assert ran == ["npc-click", "ego-thumb"]


def test_memory_reserved_for_a_catalogue_rebuild_is_not_given_to_thumbnails(monkeypatch):
    """The rebuild child grows to ~2 GB after thumbnails were admitted against what was free when they started:
    on a laptop with 6 GB available that pushed it to 1.1 GB. While it runs, its budget counts as taken."""
    from limbex.backend import prio
    monkeypatch.setattr(prio, "available_mb", lambda: 4000)
    q = PreviewQueue(1, lambda fn, *a: a[0])
    assert q.run(None, "before", lane="thumb", mb=1500) == "before"
    q.reserved_mb = 2000
    with pytest.raises(prio.Deferred):
        q.run(None, "during", lane="thumb", mb=1500)
    assert q.run(None, "clicked", lane="select", mb=1500) == "clicked"
