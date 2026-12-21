"""Persistent SQLite catalog: physical assets per bundle (incremental by size+mtime), semantic entities with facets,
and cached previews tied to the bundles they came from (a game update invalidates only what it touched)."""
import json
import os
import re
import sqlite3
import threading
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS bundle(path TEXT PRIMARY KEY, size INT, mtime INT, sig TEXT);
CREATE TABLE IF NOT EXISTS asset(bundle TEXT, path_id INT, type TEXT, name TEXT, container TEXT);
CREATE INDEX IF NOT EXISTS asset_bundle ON asset(bundle);
CREATE INDEX IF NOT EXISTS asset_type_name ON asset(type, name);
CREATE INDEX IF NOT EXISTS asset_type_container ON asset(type, container);
CREATE TABLE IF NOT EXISTS cab(name TEXT PRIMARY KEY, bundle TEXT);
CREATE TABLE IF NOT EXISTS dep(bundle TEXT, cab TEXT);
CREATE INDEX IF NOT EXISTS dep_bundle ON dep(bundle);
CREATE TABLE IF NOT EXISTS entity(kind TEXT, key TEXT, names TEXT, sort TEXT, data TEXT, search TEXT, PRIMARY KEY(kind, key));
CREATE TABLE IF NOT EXISTS facet(kind TEXT, key TEXT, facet TEXT, value TEXT, labels TEXT, source TEXT);
CREATE INDEX IF NOT EXISTS facet_kf ON facet(kind, facet, value);
CREATE INDEX IF NOT EXISTS facet_key ON facet(kind, key);
CREATE TABLE IF NOT EXISTS link(kind TEXT, key TEXT, bundle TEXT, path_id INT, role TEXT);
CREATE TABLE IF NOT EXISTS preview(kind TEXT, key TEXT, what TEXT, file TEXT, bundles TEXT, sig TEXT, PRIMARY KEY(kind, key, what));
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS scan_error(path TEXT PRIMARY KEY, error TEXT);
"""


def bundle_files(cache_dir, game_dir=None):
    files = sorted(str(p) for p in Path(cache_dir).glob("*/*/__data")) if cache_dir else []
    if game_dir:  # the install's own asset files hold fonts and some UI
        from . import paths
        gd = paths.game_data(game_dir)
        files += sorted(str(p) for p in gd.iterdir() if p.suffix == ".assets" or (p.name.startswith("level") and p.suffix == ""))
    return files


SCAN_BASE_MB = 150  # a scan process: interpreter + UnityPy + one parsed file


def scan_mb(path):
    """Memory a scan of this file needs: twice what gets decompressed (the header scan: its serialized files;
    the full loader, for anything else: all of it)."""
    from . import bundlehead
    try:
        ser, _ = bundlehead.sizes(path)
    except bundlehead.Unsupported:
        ser = os.path.getsize(path) if os.path.exists(path) else 0
    return SCAN_BASE_MB + 2 * ser / 1e6


class Catalog:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.lock = threading.RLock()
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")  # readers keep the last committed catalog while a rebuild writes
            self.db.executescript(SCHEMA)
            if "used" not in [r[1] for r in self.db.execute("PRAGMA table_info(preview)")]:  # catalogs before 0.5
                self.db.execute("ALTER TABLE preview ADD COLUMN used REAL DEFAULT 0")

    # ── physical assets
    def plan_scan(self, cache_dir, game_dir=None):
        """-> {path: (size, mtime_ns)} of bundles to (re)scan. Bundles gone from disk are dropped now; nothing else
        is deleted until its rescan stores new rows, so an interrupted scan leaves every bundle with rows."""
        from . import index
        files = bundle_files(cache_dir, game_dir)
        stat = {}
        for f in files:
            st = os.stat(f)
            stat[f] = (st.st_size, st.st_mtime_ns)
        with self.lock, self.db:
            if self.meta("scanner") != str(index.VERSION):  # new index format: rescan everything
                self.db.execute("DELETE FROM bundle")
                self.meta("scanner", str(index.VERSION))
            known = {p: (sz, m) for p, sz, m in self.db.execute("SELECT path, size, mtime FROM bundle")}
            # everything any table still mentions: a format change empties `bundle` but not the rows
            seen = set(known) | {r[0] for t in ("asset", "cab", "dep") for r in self.db.execute(f"SELECT DISTINCT bundle FROM {t}")}
            for p in seen - set(files):
                self._drop(p)
            self.db.execute("DELETE FROM scan_error WHERE path NOT IN (%s)" % ",".join("?" * len(files)), files) if files \
                else self.db.execute("DELETE FROM scan_error")
            todo = {f: stat[f] for f in files if known.get(f) != stat[f]}
            self.meta("scan_pending", str(len(todo)))
        return todo

    def _drop(self, p):
        for t, col in (("asset", "bundle"), ("cab", "bundle"), ("dep", "bundle"), ("bundle", "path")):
            self.db.execute(f"DELETE FROM {t} WHERE {col}=?", (p,))

    def store_scan(self, f, st, rows, cabs, deps):
        """One bundle's scan result, replacing its old rows in one transaction. A failed scan (ERROR row) keeps the
        old rows, records the error and stores no signature, so the next rescan tries again. -> ok."""
        err = next((r[3] for r in rows if r[2] == "ERROR"), None)
        with self.lock, self.db:
            if err is not None:
                self.db.execute("INSERT OR REPLACE INTO scan_error VALUES (?,?)", (f, err))
                return False
            self._drop(f)
            self.db.executemany("INSERT INTO asset VALUES (?,?,?,?,?)", rows)
            self.db.executemany("INSERT OR REPLACE INTO cab VALUES (?,?)", cabs)
            self.db.executemany("INSERT INTO dep VALUES (?,?)", deps)
            self.db.execute("INSERT OR REPLACE INTO bundle VALUES (?,?,?,?)", (f, *st, f"{st[0]}:{st[1]}"))
            self.db.execute("DELETE FROM scan_error WHERE path=?", (f,))
            self.db.execute("UPDATE meta SET v = max(0, v - 1) WHERE k = 'scan_pending'")
        return True

    def state(self):
        """For diagnostics: is the catalog complete? pending = bundles still to rescan, errors = [(path, error)]."""
        with self.lock:
            pending = int(self.meta("scan_pending") or 0)
            errors = list(self.db.execute("SELECT path, error FROM scan_error ORDER BY path"))
        return {"complete": not pending and not errors, "pending": pending, "errors": errors}

    def scan(self, cache_dir, game_dir=None, procs=1, progress=None, unity_version=None):
        """Plan, scan, store in this process or a plain pool (CLI/tests; the app schedules scans as budgeted jobs)."""
        from . import index, unity
        from .backend.lifetime import worker_init
        todo = self.plan_scan(cache_dir, game_dir)
        done = failed = 0

        def got(f, result):
            nonlocal done, failed
            failed += not self.store_scan(f, todo[f], *result)
            done += 1
            progress and progress(done, len(todo))
        if procs <= 1:
            for f in todo:
                got(f, index._scan(f))
        else:
            with ProcessPoolExecutor(procs, mp_context=get_context("spawn"), initializer=worker_init,
                                     initargs=(unity.use_cab_map, ({}, unity_version or unity.UnityPy.config.FALLBACK_UNITY_VERSION))) as ex:
                futs = {ex.submit(index._scan, f): f for f in todo}
                for fu in as_completed(futs):
                    got(futs[fu], fu.result())
        return {"changed": len(todo), "failed": failed, "total": len(bundle_files(cache_dir, game_dir))}

    def scan_with(self, sched, cache_dir, game_dir=None, progress=None, cancelled=lambda: False, warn=None):
        """Scan as budgeted scheduler jobs (memory admission, retry alone once, cancel); each result is stored when it
        arrives, so cancel or a crash keeps everything finished so far and the next scan resumes."""
        from .kinds import Job
        todo = self.plan_scan(cache_dir, game_dir)
        jobs = [Job(f, f, st[0], "limbex.index:_scan", {"path": f}, mb=scan_mb(f)) for f, st in todo.items()]
        failed = 0

        def got(r):
            nonlocal failed
            f = r.job.unit
            res = r.value if r.ok else ([(f, 0, "ERROR", r.error, "")], [], [])
            failed += not self.store_scan(f, todo[f], *res)
        sched.run(jobs, progress, cancelled, warn=warn, on_result=got)
        return {"changed": len(todo), "failed": failed, "total": len(bundle_files(cache_dir, game_dir))}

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
        self.put_all({kind: items})

    def put_all(self, by_kind, only=False):
        """{kind: [(Entity, [Facet])]}: replaces those kinds in one transaction (never a half-rebuilt catalog).
        only: also drop every other kind (a full rebuild: kinds an older limbex had don't linger)."""
        with self.lock, self.db:
            if only:
                q = ",".join("?" * len(by_kind)) or "''"
                for t in ("entity", "facet"):
                    self.db.execute(f"DELETE FROM {t} WHERE kind NOT IN ({q})", list(by_kind))
            for kind, items in by_kind.items():
                self._put(kind, items)

    def _put(self, kind, items):
        if True:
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

    def _where(self, kind, filters, search):
        q, a = " WHERE kind=?", [kind]
        for facet, values in (filters or {}).items():
            if values:
                q += f" AND key IN (SELECT key FROM facet WHERE kind=? AND facet=? AND value IN ({','.join('?' * len(values))}))"
                a += [kind, facet, *values]
        if search:  # substring over the lowercased names and labels: Hangul and kana need no tokenizer at this size
            q += " AND instr(search, ?) > 0"; a.append(search.lower())
        return q, a

    def cards(self, kind, filters, search=""):
        """The grid's rows: key, names, rank and facet values; never the entity data (the inspector asks per entity)."""
        w, a = self._where(kind, filters, search)
        with self.lock:
            rows = list(self.db.execute(f"SELECT key, names, sort, json_extract(data, '$.rank') FROM entity{w}", a))
            fac = {}
            for k, f, v in self.db.execute("SELECT key, facet, value FROM facet WHERE kind=? ORDER BY rowid", (kind,)):
                fac.setdefault(k, {}).setdefault(f, []).append(v)
        rows.sort(key=lambda r: json.loads(r[2]))
        return [{"key": k, "names": json.loads(n), "rank": rank, "facets": fac.get(k, {})} for k, n, _, rank in rows]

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

    def facet_values(self, kind):
        """[{facet, value, labels, source, count}]: the filter bar's values, counted in SQL (one parse per value)."""
        with self.lock:
            rows = self.db.execute("SELECT facet, value, min(labels), min(source), count(*) FROM facet WHERE kind=? "
                                   "GROUP BY facet, value ORDER BY min(rowid)", (kind,)).fetchall()
        return [{"facet": f, "value": v, "labels": json.loads(l), "source": s, "count": n} for f, v, l, s, n in rows]

    def entity(self, kind, key):
        with self.lock:
            r = self.db.execute("SELECT kind, key, names, sort, data FROM entity WHERE kind=? AND key=?", (kind, key)).fetchone()
        if not r:
            return None
        e = self._row(r)
        with self.lock:
            fs = self.db.execute("SELECT facet, value, labels, source FROM facet WHERE kind=? AND key=? ORDER BY rowid", (kind, key)).fetchall()
        e["facets"] = [{"facet": f, "value": v, "labels": json.loads(l), "source": s} for f, v, l, s in fs]
        return e

    # ── previews
    def _sig(self, bundles):
        return "|".join(self.bundle_sig(b) or "?" for b in bundles)

    def preview_put(self, kind, key, what, file, bundles):
        import time
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO preview (kind, key, what, file, bundles, sig, used) VALUES (?,?,?,?,?,?,?)",
                            (kind, key, what, file, json.dumps(list(bundles)), self._sig(bundles), time.time()))

    def preview_get(self, kind, key, what):
        import time
        with self.lock:
            r = self.db.execute("SELECT file, bundles, sig, used FROM preview WHERE kind=? AND key=? AND what=?", (kind, key, what)).fetchone()
        if not r or self._sig(json.loads(r[1])) != r[2] or not os.path.exists(r[0]):
            return None
        if time.time() - (r[3] or 0) > 3600:  # last use, for trimming; at most one write an hour per preview
            with self.lock, self.db:
                self.db.execute("UPDATE preview SET used=? WHERE kind=? AND key=? AND what=?", (time.time(), kind, key, what))
        return r[0]

    def trim_previews(self, root, limit_bytes):
        """Bound the preview folder: whole entries (root/<kind>/<key>/, keys may hold slashes), least recently used
        first, until it fits. -> bytes freed. Entries come from the preview rows; a folder no row knows isn't counted."""
        import shutil
        root = Path(root)
        if not root.is_dir():
            return 0
        with self.lock:
            rows = list(self.db.execute("SELECT kind, key, max(used) FROM preview GROUP BY kind, key"))
        entries, total = [], 0
        for kind, key, u in rows:
            ed = root / kind / key
            if ed.is_dir():
                n = sum(f.stat().st_size for f in ed.rglob("*") if f.is_file())
                entries.append((u or 0, n, kind, key, ed)); total += n
        freed = 0
        for u, n, kind, key, ed in sorted(entries):
            if total - freed <= limit_bytes:
                break
            with self.lock, self.db:
                self.db.execute("DELETE FROM preview WHERE kind=? AND key=?", (kind, key))
            shutil.rmtree(ed, ignore_errors=True)
            freed += n
        return freed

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


SOURCES = {}  # id(static row) -> the release code of the file it came from (events.code), for the event facet
TOKENS = set()  # release codes of this install's static-data file names (events.release_tokens), set per rebuild


def load_static(cat, folders):
    """{folder: [entries]} from the game's static-data TextAssets (JSON with a "list"); each row's release code goes
    to SOURCES."""
    from . import events, unity  # lazily: importing UnityPy costs ~0.5 s the window's first reply shouldn't wait for
    out = {}
    for folder in folders:
        want, codes = {}, {}
        for b, pid, _, _, cont in cat.select(type="TextAsset", container_glob=f"*/static-data/{folder}/*"):
            want.setdefault(b, set()).add(pid)
            codes[(b, pid)] = events.code(folder, os.path.basename(cont).rsplit(".", 1)[0], TOKENS)
        items = out.setdefault(folder, [])
        for b, pids in want.items():
            for o in unity.load(b).objects:
                if o.path_id in pids:
                    s = o.read().m_Script
                    try:
                        d = json.loads(s if isinstance(s, str) else s.decode("utf-8-sig"))
                    except ValueError:
                        continue
                    rows = d.get("list", []) if isinstance(d, dict) else []
                    if codes.get((b, o.path_id)):
                        for r in rows:
                            if isinstance(r, dict):
                                SOURCES[id(r)] = codes[(b, o.path_id)]
                    items += rows
    return out


def _code_sig():
    """limbex's own code and curated tables: a new version rebuilds the entities it derives."""
    import hashlib
    h, root = hashlib.sha1(), Path(__file__).parent
    for f in sorted([*root.rglob("*.py"), *root.rglob("*.json")]):
        h.update(f"{f.relative_to(root)}:{f.stat().st_size}:{f.stat().st_mtime_ns}".encode())
    return h.hexdigest()


def entity_inputs(cat, game_dir):
    """Everything entities are built from: the bundles (their scan signatures), every file of the install
    (static data, localization, sound banks) and limbex's code. Cheap: one stat walk (~9k files) and one query."""
    import hashlib
    h = hashlib.sha1(_code_sig().encode())
    with cat.lock:
        for p, sig in cat.db.execute("SELECT path, sig FROM bundle ORDER BY path"):
            h.update(f"{p}:{sig}\n".encode())
    for dp, dn, fn in sorted(os.walk(game_dir)):
        dn.sort()
        for f in sorted(fn):
            try:
                st = os.stat(os.path.join(dp, f))
            except OSError:
                continue
            h.update(f"{dp}/{f}:{st.st_size}:{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def entities_current(cat, game_dir, sig=None):
    return cat.meta("entity_inputs") == (sig or entity_inputs(cat, game_dir)) and bool(cat.counts()["entities"])


def rebuild_entities(cat, game_dir, force=False):
    """-> True if rebuilt. Skipped when nothing the entities derive from changed (a warm launch)."""
    from . import kinds
    cat.meta("game", game_dir)  # kinds that read the install (audio banks) need it on the very first build
    sig = entity_inputs(cat, game_dir)
    if not force and entities_current(cat, game_dir, sig):
        return False
    from . import events
    SOURCES.clear(); TOKENS.clear()
    static_files = []
    for r in cat.select(type="TextAsset", container_glob="*/static-data/*"):
        m = re.search(r"/static-data/([^/]+)/([^/]+)\.json$", r[4], re.I)
        if m:
            static_files.append((m[1], m[2]))
    TOKENS.update(events.release_tokens(static_files))
    memo, built = {}, {}  # static tables several kinds read (stage tables, skills) load once per rebuild
    for t in events.STATIC:
        memo.update(load_static(cat, (t,)))
    ev = events.Tagger(memo, SOURCES, load_loc(game_dir, events.LOC_TABLES))
    for kind, mod in kinds.REGISTRY.items():
        for t in mod.STATIC:
            if t not in memo:
                memo.update(load_static(cat, (t,)))
        loc = load_loc(game_dir, mod.LOC_TABLES)
        ents = mod.entities({t: memo[t] for t in mod.STATIC}, loc, cat=_Building(cat, built))
        built[kind] = [(e, mod.facets(e) + ev.facets(kind, e)) for e in ents]
    cat.put_all(built, only=True)
    cat.meta("entity_inputs", sig)
    return True


class _Building:
    """The catalog as a kind sees it mid-rebuild: kinds built earlier this run answer queries from memory
    (Encounters links units to the Enemies entries built just before it), the rest from the database."""
    def __init__(self, cat, built):
        self._cat, self._built = cat, built

    def __getattr__(self, name):
        return getattr(self._cat, name)

    def query(self, kind, filters, search=""):
        if kind not in self._built or filters or search:
            return self._cat.query(kind, filters, search)
        return sorted(({"kind": kind, "key": e.key, "names": e.names, "sort": list(e.sort), "data": e.data} for e, _ in self._built[kind]),
                      key=lambda r: r["sort"])


def rebuild_in_child(path, game_dir, force=False):
    """Worker entry: rebuild with the child's own connection (the backend keeps serving queries meanwhile)."""
    return rebuild_entities(Catalog(path), game_dir, force)
