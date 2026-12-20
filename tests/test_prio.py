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
