"""Make sure no limbex process outlives the window. Linux: die with our parent (PR_SET_PDEATHSIG). Windows: the
frontend puts the backend in a Job Object with KILL_ON_JOB_CLOSE, which children inherit. Everywhere: the backend
exits when stdin closes, after killing its workers."""
import ctypes
import signal
import sys


def die_with_parent():
    if sys.platform.startswith("linux"):
        try:
            ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGKILL)  # 1 = PR_SET_PDEATHSIG
        except OSError:
            pass


def worker_init(*init):
    """Pool initializer: die with the backend, then run the usual initializer (fn, args) if given."""
    die_with_parent()
    if init:
        init[0](*init[1])
