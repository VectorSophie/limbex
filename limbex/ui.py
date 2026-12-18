"""Shared battle UI kit (same for every sinner, exported once): every sprite in the base game's *.assets
(sins, damage types, coins, frames...) + every status-effect icon (Resources_moved/Buf) from the cache."""
import collections
import glob
import os
from multiprocessing import Pool

from . import unity
from .backend.lifetime import worker_init


def _dump(job):
    path, pids, out = job
    n = 0
    for o in unity.load(path).objects:
        if o.type.name == "Sprite" and (pids is None or o.path_id in pids):
            try:
                unity.save(o, os.path.join(out, unity.safe_name(o))); n += 1
            except Exception:
                pass
    return n


def export(game_data, rows, out, procs, init):
    jobs = [(f, None, os.path.join(out, "ui_sprites")) for f in glob.glob(os.path.join(str(game_data), "*.assets"))]
    buf = collections.defaultdict(set)
    for b, pid, t, n, c in rows:
        if t == "Sprite" and "/Resources_moved/Buf/" in c:
            buf[b].add(pid)
    jobs += [(b, p, os.path.join(out, "status_icons")) for b, p in buf.items()]
    with Pool(procs, initializer=worker_init, initargs=init) as p:
        return sum(p.map(_dump, jobs))
