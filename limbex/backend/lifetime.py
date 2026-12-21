"""Make sure no limbex process outlives the window, and none dies while its parent lives. Workers watch the process
that started them from a thread of their own and exit when it is gone: PR_SET_PDEATHSIG is tied to the spawning
*thread* (a finished job thread killed live workers), so it isn't used. Windows: the frontend also puts the backend
in a Job Object with KILL_ON_JOB_CLOSE, which children inherit. Everywhere: the backend exits when stdin closes,
after killing its workers."""
import os
import sys
import threading
import time


def _watch_parent():
    import multiprocessing
    pp = multiprocessing.parent_process()  # the process that spawned us, even if it already died before we got here
    ppid = pp.pid if pp is not None and pp.pid else os.getppid()
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, ppid)  # SYNCHRONIZE
        if not h:
            if k.GetLastError() == 87:  # ERROR_INVALID_PARAMETER: no such process, the parent is already gone
                os._exit(1)
            return

        def wait():
            k.WaitForSingleObject(h, 0xFFFFFFFF)
            os._exit(1)
    else:
        def wait():
            while os.getppid() == ppid:  # re-parented (to init / a subreaper) once the parent is gone
                time.sleep(0.5)
            os._exit(1)
    threading.Thread(target=wait, daemon=True, name="limbex-parent-watch").start()


def die_with_parent():
    _watch_parent()


def worker_init(*init):
    """Pool initializer: die with the process that started us, then run the usual initializer (fn, args) if given."""
    die_with_parent()
    if init:
        init[0](*init[1])


def lower_priority():
    """Bulk work (an export, a rebuild) yields the CPU to the window and its previews: this process and every worker it
    spawns afterwards (they inherit it) run at a lower OS priority."""
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass
