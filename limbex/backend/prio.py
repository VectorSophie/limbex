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
from concurrent.futures import Future


class Superseded(Exception):
    pass


class PreviewQueue:
    def __init__(self, workers, execute):
        self.execute, self.heap, self.cv, self.seq = execute, [], threading.Condition(), itertools.count()
        self.inflight = {}  # key -> Future shared by identical requests
        for i in range(workers):
            threading.Thread(target=self._work, daemon=True, name=f"preview-dispatch-{i}").start()

    def run(self, fn, *a, lane="thumb", key=None):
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
                heapq.heappush(self.heap, (prio, n if lane == "select" else -n, f, fn, a, key))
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

    def _work(self):
        while True:
            with self.cv:
                while not self.heap:
                    self.cv.wait()
                _, _, f, fn, a, key = heapq.heappop(self.heap)
            if not f.done():  # superseded or dropped while queued: skip
                try:
                    f.set_result(self.execute(fn, *a))
                except BaseException as e:
                    f.set_exception(e)
            with self.cv:
                if key is not None and self.inflight.get(key) is f:
                    del self.inflight[key]
