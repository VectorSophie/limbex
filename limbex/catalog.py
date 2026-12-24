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
CREATE TABLE IF NOT EXISTS delta(bundle TEXT, path_id INT, type TEXT, name TEXT, container TEXT);
CREATE TABLE IF NOT EXISTS entity_dep(kind TEXT PRIMARY KEY, deps TEXT);
CREATE TABLE IF NOT EXISTS memo(k TEXT PRIMARY KEY, sig TEXT, v TEXT);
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
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=30)  # a rebuild's publish can take a while
        self.lock = threading.RLock()
        try:
            self._init_schema()
        except sqlite3.DatabaseError:
            self.db.close()  # Windows can't move a file that's still open (the caller sets a damaged catalog aside)
            raise

    def _r(self):
        """This thread's read-only connection (write-ahead log: reads run side by side, and see the last commit)."""
        tl = self.__dict__.setdefault("_tl", threading.local())
        if getattr(tl, "c", None) is None:
            tl.c = sqlite3.connect(self.path, timeout=30, check_same_thread=False)  # close() closes them all
            tl.c.execute("PRAGMA query_only=1")
            self.__dict__.setdefault("_readers", []).append(tl.c)
        return tl.c

    def close(self):
        for c in [self.db, *self.__dict__.get("_readers", [])]:
            c.close()

    def _init_schema(self):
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

    def _tracking(self):
        return self.db.execute("SELECT 1 FROM entity_dep LIMIT 1").fetchone() is not None

    def _drop(self, p):
        if self._tracking():  # what this bundle held, for incremental reconstruction (consumed when entities publish)
            self.db.execute("INSERT INTO delta SELECT bundle, path_id, type, name, container FROM asset WHERE bundle=?", (p,))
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
            if self._tracking():
                self.db.executemany("INSERT INTO delta VALUES (?,?,?,?,?)", rows)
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
        r = self._r().execute("SELECT SUM(b.size) FROM bundle b WHERE b.path != ? AND b.path IN "
                            "(SELECT c.bundle FROM dep d JOIN cab c ON c.name = d.cab WHERE d.bundle = ?)", (bundle, bundle)).fetchone()
        return r[0] or 0

    def select(self, type=None, name_glob=None, container_glob=None, bundle=None):
        q, a = "SELECT bundle, path_id, type, name, container FROM asset WHERE 1", []
        for col, op, v in (("type", "=", type), ("name", "GLOB", name_glob), ("container", "GLOB", container_glob), ("bundle", "=", bundle)):
            if v is not None:
                q += f" AND {col} {op} ?"; a.append(v)
        return list(self._r().execute(q, a))

    def cab_map(self):
        return dict(self._r().execute("SELECT name, bundle FROM cab"))

    def bundle_sig(self, path):
        r = self._r().execute("SELECT sig FROM bundle WHERE path=?", (path,)).fetchone()
        return r[0] if r else None

    def counts(self):
        return {"bundles": self._r().execute("SELECT count(*) FROM bundle").fetchone()[0],
                "assets": self._r().execute("SELECT count(*) FROM asset").fetchone()[0],
                "entities": dict(self._r().execute("SELECT kind, count(*) FROM entity GROUP BY kind"))}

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

    def publish(self, built, event_facets, deps, sig, extra_deps=None):
        """One transaction: the rebuilt kinds' entities, the event facets (all kinds, when given), the dependency
        records, the input signature, the change record cleared. An interrupted update publishes nothing; its change
        record stays, so the next update redoes it."""
        from . import kinds
        with self.lock, self.db:
            q = ",".join("?" * len(kinds.REGISTRY))  # kinds an older limbex had don't linger
            for t in ("entity", "facet"):
                self.db.execute(f"DELETE FROM {t} WHERE kind NOT IN ({q})", list(kinds.REGISTRY))
            for kind, items in built.items():
                self._put(kind, items)
            if event_facets is not None:
                self.db.execute("DELETE FROM facet WHERE facet='event'")
                self.db.executemany("INSERT INTO facet VALUES (?,?,?,?,?,?)", [(k, key, f.facet, f.value, json.dumps(f.labels, ensure_ascii=False), f.source)
                                                                         for k, key, f in event_facets])
            for kind, d in {**deps, **(extra_deps or {})}.items():
                self.db.execute("INSERT OR REPLACE INTO entity_dep VALUES (?,?)", (kind, json.dumps(d)))
            if sig is not None:
                self.db.execute("DELETE FROM delta")
                self.db.execute("INSERT OR REPLACE INTO meta VALUES ('entity_inputs', ?)", (sig,))
                self.db.execute("INSERT OR REPLACE INTO meta VALUES ('entity_code', ?)", (_code_sig(),))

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
        rows = list(self._r().execute(f"SELECT key, names, sort, json_extract(data, '$.rank') FROM entity{w}", a))
        fac = {}
        for k, f, v in self._r().execute("SELECT key, facet, value FROM facet WHERE kind=? ORDER BY rowid", (kind,)):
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
        rows = [self._row(r) for r in self._r().execute(q, a)]
        return sorted(rows, key=lambda r: r["sort"])

    def facets(self, kind, keys=None):
        rows = self._r().execute("SELECT key, facet, value, labels, source FROM facet WHERE kind=?", (kind,)).fetchall()
        return [{"key": k, "facet": f, "value": v, "labels": json.loads(l), "source": s} for k, f, v, l, s in rows if keys is None or k in keys]

    def facet_values(self, kind):
        """[{facet, value, labels, source, count}]: the filter bar's values, counted in SQL (one parse per value)."""
        rows = self._r().execute("SELECT facet, value, min(labels), min(source), count(*) FROM facet WHERE kind=? "
                               "GROUP BY facet, value ORDER BY min(rowid)", (kind,)).fetchall()
        return [{"facet": f, "value": v, "labels": json.loads(l), "source": s, "count": n} for f, v, l, s, n in rows]

    def entity(self, kind, key):
        r = self._r().execute("SELECT kind, key, names, sort, data FROM entity WHERE kind=? AND key=?", (kind, key)).fetchone()
        if not r:
            return None
        e = self._row(r)
        fs = self._r().execute("SELECT facet, value, labels, source FROM facet WHERE kind=? AND key=? ORDER BY rowid", (kind, key)).fetchall()
        e["facets"] = [{"facet": f, "value": v, "labels": json.loads(l), "source": s} for f, v, l, s in fs]
        return e

    # ── previews
    def _sig(self, bundles):
        return "|".join(self.bundle_sig(b) or "?" for b in bundles)

    def memo(self, key, bundles, compute):
        """A value derived from bundles, kept while their signatures hold (an entity build that opens bundles, such
        as story Spine detection, needn't open them again after an update that didn't touch them)."""
        sig = self._sig(bundles)
        r = self._r().execute("SELECT sig, v FROM memo WHERE k=?", (key,)).fetchone()
        if r and r[0] == sig:
            return json.loads(r[1])
        v = compute()
        try:
            with self.lock, self.db:
                self.db.execute("INSERT OR REPLACE INTO memo VALUES (?,?,?)", (key, sig, json.dumps(v)))
        except sqlite3.OperationalError:
            pass
        return v

    def preview_put(self, kind, key, what, file, bundles):
        import time
        try:  # best effort: the preview file exists either way; a locked catalog only costs a rebuild of it later
            with self.lock, self.db:
                self.db.execute("INSERT OR REPLACE INTO preview (kind, key, what, file, bundles, sig, used) VALUES (?,?,?,?,?,?,?)",
                                (kind, key, what, file, json.dumps(list(bundles)), self._sig(bundles), time.time()))
        except sqlite3.OperationalError:
            pass

    def preview_get(self, kind, key, what):
        import time
        r = self._r().execute("SELECT file, bundles, sig, used FROM preview WHERE kind=? AND key=? AND what=?", (kind, key, what)).fetchone()
        if not r or self._sig(json.loads(r[1])) != r[2] or not os.path.exists(r[0]):
            return None
        if time.time() - (r[3] or 0) > 3600:  # last use, for trimming; at most one write an hour per preview
            try:
                with self.lock, self.db:
                    self.db.execute("UPDATE preview SET used=? WHERE kind=? AND key=? AND what=?", (time.time(), kind, key, what))
            except sqlite3.OperationalError:  # locked by a publish: the stamp can wait
                pass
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
HASHES = {}  # static folder -> {container: sha1 of its JSON}: precise invalidation (a bundle holds many tables)
TOKENS = set()  # release codes of this install's static-data file names (events.release_tokens), set per rebuild


def load_static(cat, folders):
    """{folder: [entries]} from the game's static-data TextAssets (JSON with a "list"); each row's release code goes
    to SOURCES."""
    from . import events, unity  # lazily: importing UnityPy costs ~0.5 s the window's first reply shouldn't wait for
    out = {}
    for folder in folders:
        want, codes, rows_of = {}, {}, {}
        for b, pid, _, _, cont in cat.select(type="TextAsset", container_glob=f"*/static-data/{folder}/*"):
            want.setdefault(b, set()).add(pid)
            rows_of.setdefault(b, []).append((b, pid, None, None, cont))
            codes[(b, pid)] = events.code(folder, os.path.basename(cont).rsplit(".", 1)[0], TOKENS)
        items = out.setdefault(folder, [])
        for b, pids in want.items():
            for o in unity.load(b).objects:
                if o.path_id in pids:
                    s = o.read().m_Script
                    import hashlib
                    HASHES.setdefault(folder, {})[next(r[4] for r in rows_of[b] if r[1] == o.path_id)] = \
                        hashlib.sha1(s.encode("utf-8") if isinstance(s, str) else bytes(s)).hexdigest()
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


INSTALL_ROOT = ("LimbusCompany_Data",)


def _install_digest(game_dir, patterns):
    """Stat signature of the install files matching patterns (relative to LimbusCompany_Data): a kind's install inputs."""
    import fnmatch
    import hashlib
    from . import paths
    root = paths.game_data(game_dir)
    h = hashlib.sha1()
    if not patterns or not root.is_dir():
        return h.hexdigest()
    for dp, dn, fn in sorted(os.walk(root)):
        dn.sort()
        rel = os.path.relpath(dp, root).replace(os.sep, "/")
        for f in sorted(fn):
            r = f"{rel}/{f}" if rel != "." else f
            if any(fnmatch.fnmatch(r, p) for p in patterns):
                try:
                    st = os.stat(os.path.join(dp, f))
                except OSError:
                    continue
                h.update(f"{r}:{st.st_size}:{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def _install_patterns(mod):
    """What a kind reads from the install: its localization tables, plus what it declares (INSTALL)."""
    loc = [f"Assets/Resources_moved/Localize/*/*_{t}*.json" for t in getattr(mod, "LOC_TABLES", ())]
    return loc + list(getattr(mod, "INSTALL", ()))


class _Events:  # the event facet pass, recorded like a kind (its static tables and localization)
    KIND, STATIC = "_events", ()

    @staticmethod
    def patterns():
        from . import events
        return [f"Assets/Resources_moved/Localize/*/*_{t}*.json" for t in events.LOC_TABLES]


def _static_changed(cat, glob, recorded, cache):
    """Did any static-data file matching glob change content, appear or disappear (among the changed bundles' rows)?"""
    key = ("static", glob)
    if key in cache:
        conts = cache[key]
    else:
        with cat.lock:
            touched = {c for (c,) in cat.db.execute("SELECT DISTINCT container FROM delta WHERE type='TextAsset' AND container GLOB ?", (glob,))}
        conts = {}
        if touched:
            import hashlib
            from . import unity
            now = {}
            for b, pid, _, _, cont in cat.select(type="TextAsset", container_glob=glob):
                if cont in touched:
                    now.setdefault(b, {})[pid] = cont
            for b, pids in now.items():
                for o in unity.load(b).objects:
                    if o.path_id in pids:
                        s = o.read().m_Script
                        conts[pids[o.path_id]] = hashlib.sha1(s.encode("utf-8") if isinstance(s, str) else bytes(s)).hexdigest()
            for c in touched - set(conts):
                conts[c] = None  # gone
        cache[key] = conts
    return any(recorded.get(c) != h for c, h in conts.items())


def affected_kinds(cat, game_dir):
    """Which kinds an update must rebuild (and "_events" when the event facets need recomputing): those whose recorded
    asset queries match a changed row (delta: what changed bundles held before and after), whose install inputs changed,
    or that read a kind being rebuilt; every kind when limbex's code changed or a kind has no record yet."""
    from . import kinds
    with cat.lock:
        deps = {k: json.loads(d) for k, d in cat.db.execute("SELECT kind, deps FROM entity_dep")}
    names = list(kinds.REGISTRY) + ["_events"]
    if cat.meta("entity_code") != _code_sig() or any(k not in deps for k in names):
        return set(names)
    out, cache = set(), {}
    for k in names:
        d = deps[k]
        mod = kinds.REGISTRY.get(k)
        pats = _Events.patterns() if k == "_events" else _install_patterns(mod)
        if _install_digest(game_dir, pats) != d.get("install"):
            out.add(k); continue
        for q in d.get("queries", []):
            qk = tuple(q)
            m = re.match(r"^\*/static-data/([^/]+)/\*$", q[2] or "") if q[0] == "TextAsset" and q[1] is None and q[3] is None else None
            if m:  # a static table: changed only if one of its files' content did (its bundle may hold many tables)
                if _static_changed(cat, q[2], d.get("static", {}), cache):
                    out.add(k); break
                continue
            if qk not in cache:
                sql, a = "SELECT 1 FROM delta WHERE 1", []
                for col, op, v in zip(("type", "name", "container", "bundle"), ("=", "GLOB", "GLOB", "="), q):
                    if v is not None:
                        sql += f" AND {col} {op} ?"; a.append(v)
                with cat.lock:
                    cache[qk] = cat.db.execute(sql + " LIMIT 1", a).fetchone() is not None
            if cache[qk]:
                out.add(k); break
    for k in names:  # a kind reading another kind's entries rebuilds with it
        if k not in out and set(deps[k].get("kinds", [])) & out:
            out.add(k)
    if out - {"_events"}:
        out.add("_events")  # entries changed: their event facets are recomputed
    return out


def unity_release():
    from . import unity
    unity.release_memory()


def rebuild_entities(cat, game_dir, force=False, only=None, focus=None, publish_each=False, on_kind=None):
    """Rebuild the entities whose inputs changed (affected_kinds), publish them in one transaction with their event
    facets, dependency records and the change record cleared. -> sorted list of rebuilt kinds ("_events" when only
    event facets moved), empty when nothing changed (a warm launch).
    focus(): the kind the user is looking at, asked before each next kind (it goes next, after the kinds it reads).
    publish_each: commit each kind as it finishes (a first launch: categories become usable one by one).
    on_kind(kind, state): progress ("building" / "ready")."""
    from . import events, kinds
    cat.meta("game", game_dir)  # kinds that read the install (audio banks) need it on the very first build
    sig = entity_inputs(cat, game_dir)
    if not force and only is None and entities_current(cat, game_dir, sig):
        return []
    todo = set(kinds.REGISTRY) | {"_events"} if force else (set(only) if only is not None else affected_kinds(cat, game_dir))
    if not todo:
        cat.publish({}, None, {}, sig)
        return []
    SOURCES.clear(); TOKENS.clear(); HASHES.clear()
    static_files = []
    for r in cat.select(type="TextAsset", container_glob="*/static-data/*"):
        m = re.search(r"/static-data/([^/]+)/([^/]+)\.json$", r[4], re.I)
        if m:
            static_files.append((m[1], m[2]))
    TOKENS.update(events.release_tokens(static_files))
    memo, built, deps = {}, {}, {}
    remaining = [k for k in kinds.REGISTRY if k in todo]
    tag = ev_rec = None
    if "_events" in todo:  # the tagger reads its tables up front, so they can go as soon as no kind needs them
        ev_rec = _Building(cat, built)
        for t in events.STATIC:
            memo.update(load_static(ev_rec, (t,)))
        tag = events.Tagger(memo, SOURCES, load_loc(game_dir, events.LOC_TABLES))

    def pick():
        want = focus() if focus else None
        if want in remaining:  # what it reads first (AFTER), then it
            before = [x for x in getattr(kinds.REGISTRY[want], "AFTER", ()) if x in remaining]
            return before[0] if before else want
        return remaining[0]
    while remaining:
        kind = pick()
        remaining.remove(kind)
        mod = kinds.REGISTRY[kind]
        on_kind and on_kind(kind, "building")
        rec = _Building(cat, built)
        for t in mod.STATIC:
            if t not in memo:
                memo.update(load_static(rec, (t,)))
            else:
                rec.note_static(t)
        loc = load_loc(game_dir, mod.LOC_TABLES)
        ents = mod.entities({t: memo[t] for t in mod.STATIC}, loc, cat=rec)
        built[kind] = [(e, mod.facets(e)) for e in ents]
        del ents
        need = {t for k in remaining for t in kinds.REGISTRY[k].STATIC}
        for t in [t for t in memo if t not in need]:  # tables no kind still to build reads: memory back now
            del memo[t]
        import gc
        gc.collect()  # bundle environments are reference cycles: without this they pile up kind after kind
        unity_release()
        deps[kind] = {"queries": sorted(rec.queries, key=str), "kinds": sorted(rec.kinds - {kind}),
                      "install": _install_digest(game_dir, _install_patterns(mod)), "static": rec.static_hashes()}
        if publish_each:
            cat.publish({kind: built[kind]}, None, {kind: deps[kind]}, None)
            on_kind and on_kind(kind, "ready")
    if "_events" in todo:
        rec = ev_rec
        ev = []
        for kind in kinds.REGISTRY:  # registry order: dialogue before the audio banks named after it
            ents = [e for e, _ in built[kind]] if kind in built else [Entity(r["kind"], r["key"], r["names"], tuple(r["sort"]), r["data"])
                                                                     for r in cat.query(kind, {})]
            ev += [(kind, e.key, f) for e in ents for f in tag.facets(kind, e)]
        deps["_events"] = {"queries": sorted(rec.queries, key=str), "kinds": [], "install": _install_digest(game_dir, _Events.patterns()),
                           "static": rec.static_hashes()}
    else:
        ev = None
    cat.publish({} if publish_each else built, ev, {} if publish_each else deps, sig, extra_deps=deps if publish_each else None)
    return sorted(todo)


from .kinds import Entity  # noqa: E402  (kinds imports nothing from here at import time)


class _Building:
    """The catalog as a kind sees it mid-rebuild, recording what the kind reads (its dependencies, for the next
    update): every asset query, and the other kinds it reads. Kinds built earlier this run answer from memory
    (Encounters links units to the Enemies entries built just before it), the rest from the database."""
    def __init__(self, cat, built):
        self._cat, self._built = cat, built
        self.queries, self.kinds = set(), set()

    def __getattr__(self, name):
        return getattr(self._cat, name)

    def select(self, type=None, name_glob=None, container_glob=None, bundle=None):
        self.queries.add((type, name_glob, container_glob, bundle))
        return self._cat.select(type=type, name_glob=name_glob, container_glob=container_glob, bundle=bundle)

    def note_static(self, folder):  # a static table loaded for an earlier kind: this kind reads it too
        self.queries.add(("TextAsset", None, f"*/static-data/{folder}/*", None))

    def static_hashes(self):
        """{container: sha1} of the static tables this kind read."""
        out = {}
        for t, n, c, b in self.queries:
            m = re.match(r"^\*/static-data/([^/]+)/\*$", c or "") if t == "TextAsset" and n is None and b is None else None
            if m:
                out.update(HASHES.get(m[1], {}))
        return out

    def query(self, kind, filters, search=""):
        self.kinds.add(kind)
        if kind not in self._built or filters or search:
            return self._cat.query(kind, filters, search)
        return sorted(({"kind": kind, "key": e.key, "names": e.names, "sort": list(e.sort), "data": e.data} for e, _ in self._built[kind]),
                      key=lambda r: r["sort"])

    def cards(self, kind, filters, search=""):
        self.kinds.add(kind)
        return self._cat.cards(kind, filters, search)

    def entity(self, kind, key):
        self.kinds.add(kind)
        return self._cat.entity(kind, key)


def rebuild_in_child(path, game_dir, force=False, publish_each=False, status=None, focus_file=None):
    """Worker entry: rebuild with the child's own connection (the backend keeps serving queries meanwhile). status: a
    file the child writes each kind's state to (the window shows categories as they become ready)."""
    def on_kind(kind, state):
        if status:
            try:
                d = json.loads(Path(status).read_text(encoding="utf-8")) if Path(status).exists() else {}
            except ValueError:
                d = {}
            d[kind] = state
            Path(status).write_text(json.dumps(d), encoding="utf-8")
    from .backend.lifetime import lower_priority
    lower_priority()  # the window and its previews come first

    def focus():
        try:
            return Path(focus_file).read_text(encoding="utf-8").strip() if focus_file else None
        except OSError:
            return None
    return rebuild_entities(Catalog(path), game_dir, force, focus=focus, publish_each=publish_each, on_kind=on_kind)
