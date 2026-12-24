"""Priority in front of the preview workers. The pool itself is first come, first served, so a clicked entity used to
wait behind every thumbnail already queued. Here each worker takes one task at a time from a heap:

  select   the inspected entity's preview: first; a newer selection supersedes a queued one (only the latest shows)
  lane=*   anything else (thumbnails): newest first, so the cards on screen now come before ones scrolled past

key: identical requests in flight (two cards with the same art, a repeated click) share one build.
focus(keys): the thumbnails the window still wants (on screen, and the prefetch ahead); queued ones outside it are
dropped before they start (cooperative: a build already running finishes, its result cached).
"""
import heapq
import itertools
import threading
import time
from concurrent.futures import Future

from .scheduler import available_mb

LOW_MB = 2500  # under this much available memory, previews run one at a time


class Superseded(Exception):
    pass


class Deferred(Exception):
    """A thumbnail that doesn't fit in available memory now: the window asks again later."""


HEADROOM_MB = 1500  # left to everything else when a thumbnail is admitted


class PreviewQueue:
    def __init__(self, workers, execute):
        self.execute, self.heap, self.cv, self.seq = execute, [], threading.Condition(), itertools.count()
        self.inflight = {}  # key -> Future shared by identical requests
        self.running, self.running_mb, self._avail, self._avail_t = 0, 0.0, None, 0.0
        self.reserved_mb = 0  # promised elsewhere and not yet taken (a catalogue rebuild still growing)
        for i in range(workers):
            threading.Thread(target=self._work, daemon=True, name=f"preview-dispatch-{i}").start()

    def run(self, fn, *a, lane="thumb", key=None, mb=900):
        """mb: the task's memory estimate (its bundles, by the export scheduler's formula)."""
        with self.cv:
            if key is not None and key in self.inflight and not self.inflight[key].done():
                f = self.inflight[key]
            else:
                f = Future()
                if lane == "select":
                    for item in self.heap:
                        if item[0] == 0 and not item[2].done():
                            item[2].set_exception(Superseded())
                n = next(self.seq)
                prio = {"select": 0, "prefetch": 2}.get(lane, 1)  # visible thumbnails before the prefetch ahead
                heapq.heappush(self.heap, (prio, n if lane == "select" else -n, f, fn, a, key, mb))
                if key is not None:
                    self.inflight[key] = f
                self.cv.notify()
        return f.result()

    def focus(self, keys):
        """Drop queued thumbnails (lane other than select) whose key the window no longer wants."""
        keys = set(keys)
        with self.cv:
            for item in self.heap:
                if item[0] >= 1 and item[5] is not None and item[5] not in keys and not item[2].done():
                    item[2].set_exception(Superseded())

    def _avail_mb(self):  # read at most twice a second
        if time.time() - self._avail_t > 0.5:
            self._avail, self._avail_t = available_mb(), time.time()
        return self._avail

    def _admit(self):
        """May the next task start now? Always when nothing runs; alongside others only if available memory covers
        what's running plus its estimate (and there's headroom at all)."""
        if self.running == 0:
            return True
        av = self._avail_mb()
        if av is None:
            return True
        return av >= LOW_MB and av - self.running_mb - self.reserved_mb >= self.heap[0][6] + 500

    def _work(self):
        while True:
            with self.cv:
                while not self.heap or not self._admit():  # short of memory for another alongside: wait
                    self.cv.wait(0.5)
                prio_, _, f, fn, a, key, mb = heapq.heappop(self.heap)
                av = self._avail_mb()
                if prio_ >= 1 and av is not None and mb + HEADROOM_MB > av - self.running_mb - self.reserved_mb and not f.done():
                    f.set_exception(Deferred())  # a thumbnail too big for now: never started, asked again later
                    if key is not None and self.inflight.get(key) is f:
                        del self.inflight[key]
                    continue
                self.running += 1; self.running_mb += mb
            if not f.done():  # superseded or dropped while queued: skip
                try:
                    f.set_result(self.execute(fn, *a))
                except BaseException as e:
                    f.set_exception(e)
            with self.cv:
                self.running -= 1; self.running_mb -= mb
                if key is not None and self.inflight.get(key) is f:
                    del self.inflight[key]
                self.cv.notify_all()
