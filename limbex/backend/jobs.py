"""Long operations: each runs on its own thread, reports job.progress / job.log / job.done, and can be cancelled.
Worker pools register with the job so cancel and shutdown can kill them."""
import itertools
import threading
import time
import traceback


class Cancelled(Exception):
    pass


class Failure(Exception):
    def __init__(self, code, message, detail=None):
        super().__init__(message)
        self.code, self.message, self.detail = code, message, detail or {}


class Job:
    def __init__(self, mgr, jid):
        self.mgr, self.id = mgr, jid
        self.cancelled = threading.Event()
        self.pools = []

    def progress(self, stage, done, total, note=""):
        self.mgr.emit({"event": "job.progress", "job": self.id, "stage": stage, "done": done, "total": total, "note": note})

    def log(self, text, level="info"):
        self.mgr.emit({"event": "job.log", "job": self.id, "level": level, "text": text})

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled()

    def kill_workers(self):
        for ex in self.pools:
            for p in list((getattr(ex, "_processes", None) or {}).values()):  # None once the pool has shut down
                try:
                    p.kill()
                except Exception:
                    pass
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass


class JobManager:
    def __init__(self, emit):
        self.emit, self.jobs, self.ids, self.lock = emit, {}, itertools.count(1), threading.Lock()

    def start(self, fn, *args):
        """fn(job, *args) -> result dict. Returns the job id at once."""
        job = Job(self, f"j{next(self.ids)}")
        with self.lock:
            self.jobs[job.id] = job

        def run():
            try:
                res = fn(job, *args)
                job.check()
                self.emit({"event": "job.done", "job": job.id, "ok": True, "result": res})
            except Cancelled:
                self.emit({"event": "job.done", "job": job.id, "ok": False, "error": {"code": "cancelled", "message": "Cancelled."}})
            except Failure as f:
                self.emit({"event": "job.done", "job": job.id, "ok": False, "error": {"code": f.code, "message": f.message, "detail": f.detail}})
            except Exception as e:
                if job.cancelled.is_set():
                    self.emit({"event": "job.done", "job": job.id, "ok": False, "error": {"code": "cancelled", "message": "Cancelled."}})
                else:
                    self.emit({"event": "job.done", "job": job.id, "ok": False, "error": {
                        "code": "internal", "message": f"Something went wrong: {e}", "detail": {"trace": traceback.format_exc()}}})
            finally:
                job.kill_workers()
                with self.lock:
                    self.jobs.pop(job.id, None)

        threading.Thread(target=run, daemon=True, name=job.id).start()
        return job.id

    def cancel(self, jid):
        with self.lock:
            job = self.jobs.get(jid)
        if not job:
            return False
        job.cancelled.set()
        # give the job time to stop between work units (grace: 2 s, longer for a job whose child cleans up after
        # itself), then kill whatever is still running
        threading.Timer(getattr(job, "grace", 2.0), job.kill_workers).start()
        return True

    def shutdown(self):
        with self.lock:
            jobs = list(self.jobs.values())
        for j in jobs:
            j.cancelled.set()
            j.kill_workers()
        t = time.time()
        while self.jobs and time.time() - t < 3:
            time.sleep(0.05)
