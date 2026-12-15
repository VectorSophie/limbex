import argparse
import logging
import sys

from .lifetime import die_with_parent
from .server import Server


def main():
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
    stdout = open(sys.stdout.fileno(), "w", encoding="utf-8", closefd=False)
    sys.stdout = sys.stderr  # stray prints must never corrupt the protocol
    Server(stdout, app_dir, base).run(stdin)


if __name__ == "__main__":
    main()
