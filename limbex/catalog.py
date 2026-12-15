"""Persistent SQLite catalog: physical assets per bundle (incremental by size+mtime), semantic entities with facets,
and cached previews tied to the bundles they came from (a game update invalidates only what it touched)."""
import json
import os
import sqlite3
import threading
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path

from . import index, unity

SCHEMA = """
CREATE TABLE IF NOT EXISTS bundle(path TEXT PRIMARY KEY, size INT, mtime INT, sig TEXT);
CREATE TABLE IF NOT EXISTS asset(bundle TEXT, path_id INT, type TEXT, name TEXT, container TEXT);
CREATE INDEX IF NOT EXISTS asset_bundle ON asset(bundle);
CREATE INDEX IF NOT EXISTS asset_type_name ON asset(type, name);
CREATE TABLE IF NOT EXISTS cab(name TEXT PRIMARY KEY, bundle TEXT);
CREATE TABLE IF NOT EXISTS dep(bundle TEXT, cab TEXT);
CREATE INDEX IF NOT EXISTS dep_bundle ON dep(bundle);
CREATE TABLE IF NOT EXISTS entity(kind TEXT, key TEXT, names TEXT, sort TEXT, data TEXT, search TEXT, PRIMARY KEY(kind, key));
CREATE TABLE IF NOT EXISTS facet(kind TEXT, key TEXT, facet TEXT, value TEXT, labels TEXT, source TEXT);
CREATE INDEX IF NOT EXISTS facet_kf ON facet(kind, facet, value);
CREATE TABLE IF NOT EXISTS link(kind TEXT, key TEXT, bundle TEXT, path_id INT, role TEXT);
CREATE TABLE IF NOT EXISTS preview(kind TEXT, key TEXT, what TEXT, file TEXT, bundles TEXT, sig TEXT, PRIMARY KEY(kind, key, what));
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def bundle_files(cache_dir, game_dir=None):
    files = sorted(str(p) for p in Path(cache_dir).glob("*/*/__data")) if cache_dir else []
    if game_dir:  # the install's own asset files hold fonts and some UI
        from . import paths
        gd = paths.game_data(game_dir)
        files += sorted(str(p) for p in gd.iterdir() if p.suffix == ".assets" or (p.name.startswith("level") and p.suffix == ""))
    return files


class Catalog:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.lock = threading.RLock()
        with self.lock:
            self.db.executescript(SCHEMA)

    # ── physical assets
    def scan(self, cache_dir, game_dir=None, procs=1, progress=None, unity_version=None):
        files = bundle_files(cache_dir, game_dir)
        if self.meta("scanner") != str(index.VERSION):
            with self.lock, self.db:
                self.db.execute("DELETE FROM bundle")
        with self.lock:
            known = {p: (s, m) for p, s, m in self.db.execute("SELECT path, size, mtime FROM bundle")}
        stat = {}
        for f in files:
            st = os.stat(f)
            stat[f] = (st.st_size, st.st_mtime_ns)
        todo = [f for f in files if known.get(f) != stat[f]]
        gone = set(known) - set(files)
        with self.lock, self.db:
            for p in gone | set(todo):
                self.db.execute("DELETE FROM asset WHERE bundle=?", (p,))
                self.db.execute("DELETE FROM cab WHERE bundle=?", (p,))
                self.db.execute("DELETE FROM dep WHERE bundle=?", (p,))
                self.db.execute("DELETE FROM bundle WHERE path=?", (p,))
        done = 0

        def store(f, rows, cabs, deps):
            with self.lock, self.db:
                self.db.executemany("INSERT INTO asset VALUES (?,?,?,?,?)", rows)
                self.db.executemany("INSERT OR REPLACE INTO cab VALUES (?,?)", cabs)
                self.db.executemany("INSERT INTO dep VALUES (?,?)", deps)
                s, m = stat[f]
                self.db.execute("INSERT OR REPLACE INTO bundle VALUES (?,?,?,?)", (f, s, m, f"{s}:{m}"))

        if procs <= 1:
            for f in todo:
                store(f, *index._scan(f)); done += 1
                progress and progress(done, len(todo))
        else:
            with ProcessPoolExecutor(procs, mp_context=get_context("spawn"), initializer=unity.use_cab_map,
                                     initargs=({}, unity_version or unity.UnityPy.config.FALLBACK_UNITY_VERSION)) as ex:
                futs = {ex.submit(index._scan, f): f for f in todo}
                for fu in as_completed(futs):
                    store(futs[fu], *fu.result()); done += 1
                    progress and progress(done, len(todo))
        self.meta("scanner", str(index.VERSION))
        return {"changed": len(todo), "total": len(files)}

    def dep_bytes(self, bundle):
        """Bytes of the other bundles this one references directly: what loading its objects may pull in. Not the
        whole chain: a dependency's own dependencies load only if a read object points there."""
        with self.lock:
            r = self.db.execute("SELECT SUM(b.size) FROM bundle b WHERE b.path != ? AND b.path IN "
                                "(SELECT c.bundle FROM dep d JOIN cab c ON c.name = d.cab WHERE d.bundle = ?)", (bundle, bundle)).fetchone()
        return r[0] or 0

    def select(self, type=None, name_glob=None, container_glob=None, bundle=None):
        q, a = "SELECT bundle, path_id, type, name, container FROM asset WHERE 1", []
        for col, op, v in (("type", "=", type), ("name", "GLOB", name_glob), ("container", "GLOB", container_glob), ("bundle", "=", bundle)):
            if v is not None:
                q += f" AND {col} {op} ?"; a.append(v)
        with self.lock:
            return list(self.db.execute(q, a))

    def cab_map(self):
        with self.lock:
            return dict(self.db.execute("SELECT name, bundle FROM cab"))

    def bundle_sig(self, path):
        with self.lock:
            r = self.db.execute("SELECT sig FROM bundle WHERE path=?", (path,)).fetchone()
        return r[0] if r else None

    def counts(self):
        with self.lock:
            return {"bundles": self.db.execute("SELECT count(*) FROM bundle").fetchone()[0],
                    "assets": self.db.execute("SELECT count(*) FROM asset").fetchone()[0],
                    "entities": dict(self.db.execute("SELECT kind, count(*) FROM entity GROUP BY kind"))}

    # ── entities
    def put_entities(self, kind, items):
        """items: [(Entity, [Facet])] — replaces every entity of this kind."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM entity WHERE kind=?", (kind,))
            self.db.execute("DELETE FROM facet WHERE kind=?", (kind,))
            for e, fs in items:
                search = " ".join([e.key, *e.names.values(), *[l for f in fs for l in f.labels.values() if l]]).lower()
                self.db.execute("INSERT INTO entity VALUES (?,?,?,?,?,?)", (kind, e.key, json.dumps(e.names, ensure_ascii=False),
                                json.dumps(list(e.sort)), json.dumps(e.data, ensure_ascii=False), search))
                self.db.executemany("INSERT INTO facet VALUES (?,?,?,?,?,?)",
                                    [(kind, e.key, f.facet, f.value, json.dumps(f.labels, ensure_ascii=False), f.source) for f in fs])

    def _row(self, r):
        return {"kind": r[0], "key": r[1], "names": json.loads(r[2]), "sort": json.loads(r[3]), "data": json.loads(r[4])}

    def query(self, kind, filters, search=""):
        q, a = "SELECT kind, key, names, sort, data FROM entity WHERE kind=?", [kind]
        for facet, values in (filters or {}).items():
            if values:
                q += f" AND key IN (SELECT key FROM facet WHERE kind=? AND facet=? AND value IN ({','.join('?' * len(values))}))"
                a += [kind, facet, *values]
        if search:
            q += " AND instr(search, ?) > 0"; a.append(search.lower())
        with self.lock:
            rows = [self._row(r) for r in self.db.execute(q, a)]
        return sorted(rows, key=lambda r: r["sort"])

    def facets(self, kind, keys=None):
        with self.lock:
            rows = self.db.execute("SELECT key, facet, value, labels, source FROM facet WHERE kind=?", (kind,)).fetchall()
        return [{"key": k, "facet": f, "value": v, "labels": json.loads(l), "source": s} for k, f, v, l, s in rows if keys is None or k in keys]

    def entity(self, kind, key):
        with self.lock:
            r = self.db.execute("SELECT kind, key, names, sort, data FROM entity WHERE kind=? AND key=?", (kind, key)).fetchone()
        if not r:
            return None
        e = self._row(r)
        e["facets"] = [{k: v for k, v in f.items() if k != "key"} for f in self.facets(kind, {key})]
        return e

    # ── previews
    def _sig(self, bundles):
        return "|".join(self.bundle_sig(b) or "?" for b in bundles)

    def preview_put(self, kind, key, what, file, bundles):
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO preview VALUES (?,?,?,?,?,?)",
                            (kind, key, what, file, json.dumps(list(bundles)), self._sig(bundles)))

    def preview_get(self, kind, key, what):
        with self.lock:
            r = self.db.execute("SELECT file, bundles, sig FROM preview WHERE kind=? AND key=? AND what=?", (kind, key, what)).fetchone()
        if not r or self._sig(json.loads(r[1])) != r[2] or not os.path.exists(r[0]):
            return None
        return r[0]

    def meta(self, k, v=None):
        with self.lock, self.db:
            if v is not None:
                self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (k, v))
            r = self.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else None


def load_loc(game_dir, tables, langs=("en", "kr", "jp")):
    """{lang: {table: {id: entry}}} from every <LANG>_<table>*.json (the game splits tables per update)."""
    from . import paths
    base, out = paths.localize_dir(game_dir), {}
    for lang in langs:
        for t in tables:
            d = out.setdefault(lang, {}).setdefault(t, {})
            for f in sorted((base / lang).glob(f"{lang.upper()}_{t}*.json")):
                try:
                    for x in json.loads(f.read_text(encoding="utf-8-sig")).get("dataList", []):
                        d[x["id"]] = x
                except (ValueError, KeyError, OSError):
                    pass
    return out


def load_static(cat, folders):
    """{folder: [entries]} from the game's static-data TextAssets (JSON with a "list")."""
    out = {}
    for folder in folders:
        want = {}
        for b, pid, *_ in cat.select(type="TextAsset", container_glob=f"*/static-data/{folder}/*"):
            want.setdefault(b, set()).add(pid)
        items = out.setdefault(folder, [])
        for b, pids in want.items():
            for o in unity.load(b).objects:
                if o.path_id in pids:
                    s = o.read().m_Script
                    try:
                        d = json.loads(s if isinstance(s, str) else s.decode("utf-8-sig"))
                    except ValueError:
                        continue
                    items += d.get("list", []) if isinstance(d, dict) else []
    return out


def rebuild_entities(cat, game_dir):
    from . import kinds
    for kind, mod in kinds.REGISTRY.items():
        static = load_static(cat, mod.STATIC)
        loc = load_loc(game_dir, mod.LOC_TABLES)
        cat.put_entities(kind, [(e, mod.facets(e)) for e in mod.entities(static, loc)])
