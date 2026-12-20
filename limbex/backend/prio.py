"""Priority in front of the preview workers. The pool itself is first come, first served, so a clicked entity used to
wait behind every thumbnail already queued. Here each worker takes one task at a time from a heap:

  select   the inspected entity's preview: first; a newer selection supersedes a queued one (only the latest shows)
  lane=*   anything else (thumbnails): newest first, so the cards on screen now come before ones scrolled past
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
        for i in range(workers):
            threading.Thread(target=self._work, daemon=True, name=f"preview-dispatch-{i}").start()

    def run(self, fn, *a, lane="thumb"):
        f = Future()
        with self.cv:
            if lane == "select":
                for item in self.heap:
                    if item[0] == 0 and not item[2].done():
                        item[2].set_exception(Superseded())
            n = next(self.seq)
            heapq.heappush(self.heap, (0 if lane == "select" else 1, n if lane == "select" else -n, f, fn, a))
            self.cv.notify()
        return f.result()

    def _work(self):
        while True:
            with self.cv:
                while not self.heap:
                    self.cv.wait()
                _, _, f, fn, a = heapq.heappop(self.heap)
            if f.done():  # superseded while queued
                continue
            try:
                f.set_result(self.execute(fn, *a))
            except BaseException as e:
                f.set_exception(e)
