import argparse
import logging
import os
import sys

from .lifetime import die_with_parent
from .server import Server


def harden_env():
    # Windows: shutil.which / bare names otherwise look in the current folder first (a planted vgmstream-cli.exe)
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"


def _poll_delay(idle_s):
    """Seconds between stdin polls on Windows: quick while the window is talking (a fixed 20 ms used to add to every
    request), slower once it's quiet."""
    return 0.002 if idle_s < 3 else 0.01


def request_lines(f):
    """Request lines from stdin. Windows: never leave a read pending on the pipe while idle. A thread blocked in a
    synchronous read of an anonymous pipe stalls every spawn-started worker in CPython (their start-up handshake
    waits on it), so the backend reads only what PeekNamedPipe says has arrived."""
    if sys.platform != "win32":
        yield from f
        return
    import _winapi
    import msvcrt
    import time
    fd = f.fileno()
    h = msvcrt.get_osfhandle(fd)
    try:
        _winapi.PeekNamedPipe(h, 0)
    except OSError:  # a console or a file, not a pipe: plain reads can't stall anything
        yield from f
        return
    buf, last = b"", time.monotonic()
    while True:
        try:
            avail = _winapi.PeekNamedPipe(h, 0)[0]
        except OSError:  # the writer closed its end: end of input
            break
        if not avail:
            time.sleep(_poll_delay(time.monotonic() - last))
            continue
        last = time.monotonic()
        chunk = os.read(fd, avail)  # returns at once: that much is waiting
        if not chunk:
            break
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            yield line.decode("utf-8", "replace") + "\n"
    if buf:
        yield buf.decode("utf-8", "replace")


def main():
    harden_env()
    import multiprocessing
    multiprocessing.set_start_method("spawn", force=True)
    ap = argparse.ArgumentParser(prog="python -m limbex.backend")
    ap.add_argument("--app-dir", help="catalog / previews / settings folder (default: per-user cache folder)")
    a = ap.parse_args()
    die_with_parent()
    from .. import paths
    base = paths.Path(a.app_dir) if a.app_dir else paths.app_dir()
    app_dir = paths.data_dir(base)
    app_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=str(app_dir / "backend.log"),
                        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # protocol is UTF-8 regardless of the Windows code page
    stdin = open(sys.stdin.fileno(), "r", encoding="utf-8", errors="replace", closefd=False)
    stdout = open(sys.stdout.fileno(), "w", encoding="utf-8", newline="\n", closefd=False)
    sys.stdout = sys.stderr  # stray prints must never corrupt the protocol
    Server(stdout, app_dir, base).run(request_lines(stdin))


if __name__ == "__main__":
    main()
