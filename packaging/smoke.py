"""Smoke-test a limbex backend interpreter (packaged runtime or dev venv). Stdlib only; no game data needed.

  python packaging/smoke.py <path to python> [--require-vgmstream=yes|no]

Checks: engine + native deps import under -I; backend hello/protocol; vgmstream resolves; a real spawn-pool worker
starts; closing stdin ends the backend and the worker (the "closing limbex leaves nothing running" guarantee).
"""
import json
import os
import subprocess
import sys
import tempfile
import time

IMPORTS = "import limbex, limbex.backend.server, UnityPy, UnityPy.export, PIL.Image, lz4, brotli, etcpak, astc_encoder, texture2ddecoder"


def alive(pid):
    if sys.platform == "win32":  # os.kill(pid, 0) would send CTRL_C_EVENT on Windows
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a zombie is dead for our purposes
        return open(f"/proc/{pid}/stat").read().split()[2] != "Z"
    except OSError:
        return True


def main(py, need_vgm):
    def step(msg):
        print(f"ok   {msg}", flush=True)

    r = subprocess.run([py, "-I", "-c", IMPORTS], capture_output=True, text=True)
    assert r.returncode == 0, f"imports failed:\n{r.stderr}"
    step("engine and native dependencies import")
    with tempfile.TemporaryDirectory(prefix="limbex-smoke-") as app_dir:
        p = subprocess.Popen([py, "-I", "-m", "limbex.backend", "--app-dir", app_dir], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True, encoding="utf-8", env=dict(os.environ, LIMBEX_DEBUG="1"))
        n = [0]

        def call(method, **params):
            n[0] += 1
            p.stdin.write(json.dumps({"v": 1, "id": n[0], "method": method, "params": params}) + "\n")
            p.stdin.flush()
            return n[0]

        def until(pred, what, timeout=60):
            end = time.time() + timeout
            for line in p.stdout:  # shortcut: no read timeout on a blocked readline; CI's job timeout covers a hang
                m = json.loads(line)
                if pred(m):
                    return m
                assert time.time() < end, f"timed out waiting for {what}"
            raise AssertionError(f"backend exited while waiting for {what} (code {p.wait()})")

        try:
            hello = until(lambda m: m.get("event") == "hello", "hello", 20)
            assert hello["protocol"] == 1, hello
            step(f"hello, protocol 1, engine {hello['engine']}")
            i = call("deps.status")
            vgm = until(lambda m: m.get("id") == i, "deps.status")["result"]["vgmstream"]
            assert vgm or not need_vgm, "vgmstream not found next to the package"
            step(f"vgmstream: {vgm}")
            i = call("debug.sleep_job", seconds=60)
            job = until(lambda m: m.get("id") == i, "debug.sleep_job")["result"]["job"]
            text = until(lambda m: m.get("event") == "job.log" and m.get("job") == job, "worker start")["text"]
            wpid = int(text.split()[-1])
            assert alive(wpid)
            step(f"spawned worker {wpid} running")
            p.stdin.close()
            p.wait(timeout=10)
            end = time.time() + 5
            while alive(wpid) and time.time() < end:
                time.sleep(0.1)
            assert not alive(wpid), f"worker {wpid} still running after the backend exited"
            step("worker gone after stdin EOF")
        finally:
            if p.poll() is None:
                p.kill()
    print("smoke ok")


if __name__ == "__main__":
    need = "--require-vgmstream=no" not in sys.argv
    main(sys.argv[1], need)
