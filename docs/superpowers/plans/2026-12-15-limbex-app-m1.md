# limbex app — milestone 1 (identities end-to-end) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A portable limbex app (Windows ZIP + Linux build) whose raylib window finds the install, indexes it
progressively, shows identities with the game-skinned UI, and exports any selection with real progress, cancel and
options — on a category-agnostic backend shared with the CLI.

**Architecture:** `limbex/` engine (existing modules + kind registry + SQLite catalog) ← `limbex/backend/`
(persistent JSON-lines server, scheduler, jobs) ← `app/` (C, raylib; talks to the backend over stdin/stdout).
`packaging/` assembles embeddable Python + wheels + vgmstream + exe. CLI keeps working on the same engine.

**Tech Stack:** Python 3.12 (dev venv 3.11 ok), UnityPy, Pillow, sqlite3, pytest; C11, raylib 5.5, cJSON 1.7.18,
CMake ≥ 3.20; GitHub Actions (windows-latest, ubuntu-latest).

**Spec:** `docs/superpowers/specs/2026-12-15-limbex-app-design.md`

## Global Constraints

- Never commit or package Project Moon assets, fonts, extracted output, proprietary fixtures; no FMOD libraries
  (`fmod_toolkit`, `pyfmodex` excluded from packages), no Spine runtimes.
- Protocol: JSON lines UTF-8, `"v":1`; first backend line `{"event":"hello","protocol":1,...}`.
- PNG levels: fast = zlib 1 (default), balanced = 6, small = 9; all lossless.
- Memory estimate per unit: 95 MB + 29 × bundle MB; budget = min(config, 60% of available RAM); giant units alone.
- Multiprocessing start method `spawn` on every OS.
- Spine converter pin v3.8, sha256 `b2ca82e46f1f4ca463abf0ccfab32e3c01eb0dd89fc7289b6478f728ca8ed68a`.
- Colours: ink #080707, cream #ECCAA2, bronze #AD754A, dim #80705C, text #DED6C8, orange #FF8500 (selection/000
  only), line #473D2C, crimson #980000, rose #D65C52.
- Main screen shows no environment/technical info; that lives behind F1 / Settings.
- Game-data tests are `@pytest.mark.game`, skipped unless `LIMBEX_GAME` and `LIMBEX_CACHE` are set; never in CI.
- Report "verified on X" only for what was run on X.

## Review Focus

- Non-ASCII paths (Korean output folder, `C:\Users\홍길동\…` install/cache) → everything still works; test in Task 6 and
  Task 9 (Windows CI with a Korean-named temp dir).
- Game updates mid-session / cache bundles changing between index and export → export reports the unit as
  failed-stale with a rescan hint, never writes partial files silently; test in Task 2 (sig mismatch) and Task 6.
- User closes the window during an export → no worker processes survive; test in Task 3 (EOF) and Task 9 CI smoke.
- Output folder already contains a previous export → collision policy applied, nothing silently overwritten under
  `rename`; test in Task 6.
- Install found but Unity cache empty (game never launched / data not downloaded) → `env.detect` returns
  `cache_empty` with the fix text; test in Task 2.

---

### Task 1: Engine kind registry + identity kind

**Files:**
- Create: `limbex/kinds/__init__.py`, `limbex/kinds/identity.py`
- Modify: `limbex/identities.py` (filter by identity id), `limbex/__main__.py` (use registry, spawn)
- Test: `tests/test_kinds.py`

**Interfaces:**
- Produces:
  - `limbex.kinds.REGISTRY: dict[str, module]`; `limbex.kinds.get(kind: str)`
  - `Entity(kind:str, key:str, names:dict[str,str], sort:tuple, data:dict)` (dataclass, `limbex/kinds/__init__.py`)
  - `Facet(facet:str, value:str, labels:dict[str,str], source:"game"|"curated")`
  - `ContentGroup(name:str, label:dict[str,str], count:int, default:bool)`
  - `Job(unit:str, bundle:str, bundle_bytes:int, fn:str, args:dict)` — `unit` groups work per bundle; `fn` is a
    dotted worker entry point `"limbex.identities:export_one"`.
  - identity module: `KIND="identity"`, `entities(static, loc) -> list[Entity]`, `facets(e) -> list[Facet]`,
    `contents(e, counts) -> list[ContentGroup]` (poses, skill_icons, portraits, fx, spine; fx default off),
    `plan(rows, e, options) -> list[Job]`, `thumb_source(rows, e) -> (bundle, path_id) | None`,
    `anim_source(rows, e) -> (bundle, path_id) | None` (the identity's SD prefab GameObject).
  - `identities.plan(rows, sinner, only_ids: set[str] | None = None)`.

- [ ] **Step 1: Write failing tests** — `test_registry_has_identity` (`"identity" in REGISTRY`);
  `test_identity_entities_from_static` (synthetic personality rows `{"id":10813,"characterId":8,"rank":3,"season":9107,
  "associationList":["JEONG"],"unitKeywordList":["SMALL"]}` + loc → one Entity key `"10813"`, names `en/kr`,
  facets include `("sinner","8","game")`, `("season","9107","game")`, `("association","JEONG","game")`, and
  `SMALL` is not a facet); `test_plan_only_ids` (existing synthetic rows from `test_plan_identities` with
  `only_ids={"10801"}` → every job id is 10801).
- [ ] **Step 2:** `pytest tests/test_kinds.py -v` → FAIL (module missing).
- [ ] **Step 3:** Implement. `season` None → facet value `"unlisted"`; keyword `*_CANCELED` → label suffix " (legacy)"
  (reuse prep_data's rich-text strip, moved to `limbex/kinds/__init__.py:plain(text)->(str,bool)`).
  `__main__.py`: `multiprocessing.set_start_method("spawn", force=True)` in `main()`.
- [ ] **Step 4:** `pytest -q` → all pass (old 8 + new).
- [ ] **Step 5:** Commit `engine: kind registry with identity kind`.

### Task 2: Catalog (SQLite) + environment detection

**Files:**
- Create: `limbex/catalog.py`, `limbex/env.py`
- Modify: `limbex/index.py` (per-bundle incremental scan; add `Font` to KEEP), `limbex/paths.py` (appdata dir)
- Test: `tests/test_catalog.py`, `tests/test_env.py`, `tests/test_game.py` (game-marked)

**Interfaces:**
- Produces:
  - `paths.app_dir() -> Path` (`%LOCALAPPDATA%\limbex` / `$XDG_CACHE_HOME/limbex`, overridable by config `cache_dir`).
  - `env.detect(config:dict) -> dict` → `{"game":str|None,"cache":str|None,"langs":[..],"steam":str|None,
    "status":"ok"|"game_not_found"|"cache_empty"|"cache_not_found","fix":str}` (fix = user-facing sentence).
  - `Catalog(path)`: `.scan(cache_dir, game_dir, procs, progress) -> dict(changed:int, total:int)` (incremental by
    `(size, mtime_ns)`), `.rebuild_entities(game_dir)`, `.kinds() -> list[dict]`,
    `.query(kind, facet_filters:dict, search:str, lang:str) -> list[dict]`, `.entity(kind,key) -> dict`,
    `.rows_for(bundles) -> list[tuple]` (assets.tsv-compatible tuples for planners), `.bundle_sig(path) -> str`,
    `.preview_get/put(kind,key,what) -> str|None`.
  - Tables exactly as in the spec (`bundle, asset, entity, facet, link, preview`).

- [ ] **Step 1: Failing tests** — `test_scan_incremental` (scanner stubbed via `monkeypatch` on `index._scan`;
  3 fake bundles → changed 3; touch one → changed 1; delete one → its asset rows gone);
  `test_query_facets` (insert 3 entities → filter `{"sinner":["8"]}` returns 2; search `"정사"` matches kr name);
  `test_preview_invalidated_on_sig_change` (put preview with sig A, bundle sig becomes B → `preview_get` None);
  `test_env_cache_empty` (tmp game dir with `LimbusCompany_Data`, empty cache dir → status `cache_empty`, fix
  mentions launching the game once); `test_env_game_not_found`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement. Static data/localize loading moves from prep_data into `catalog.rebuild_entities`.
  Scan uses `concurrent.futures.ProcessPoolExecutor` (spawn) with `index._scan`; writes in one transaction per 50
  bundles; `progress(done,total)` callback.
- [ ] **Step 4:** `pytest -q` → pass. With game data: `LIMBEX_GAME=… LIMBEX_CACHE=… pytest -m game -k catalog` →
  199 identities, cold scan time and warm (no changes) < 3 s recorded in the commit message.
- [ ] **Step 5:** Commit `engine: incremental SQLite catalog and environment detection`.

### Task 3: Backend server + protocol v1

**Files:**
- Create: `limbex/backend/__init__.py`, `limbex/backend/__main__.py`, `limbex/backend/server.py`,
  `limbex/backend/jobs.py`, `limbex/backend/lifetime.py`, `docs/protocol.md`
- Test: `tests/test_backend.py`

**Interfaces:**
- Produces: `python -m limbex.backend [--app-dir DIR]`. `server.Server(out_stream, app_dir)` with
  `.handle(line:str)`; `@method("name")` decorator registry; `jobs.JobManager.start(fn, *a) -> job_id`,
  `.cancel(job_id)`, events `job.progress {job,stage,done,total,note}`, `job.log {job,level,text}`,
  `job.done {job,ok,result|error}`. Error codes: `bad_request, unknown_method, protocol_mismatch, game_not_found,
  cache_empty, cancelled, worker_crashed, stale_bundle, io_error, internal`.
  `lifetime.install()` — Linux `prctl(PR_SET_PDEATHSIG, SIGTERM)` via ctypes; stdin EOF → terminate pools, exit 0.
  Methods wired here: `env.detect, env.set, env.rescan, catalog.status, catalog.kinds, catalog.query,
  entity.detail, config.get, config.set, preset.list, preset.save, preset.delete, cache.info, cache.clear,
  shutdown` (+ later tasks add preview.*, export.*, deps.*).
  Config persisted at `app_dir/config.json`; presets at `app_dir/presets/<name>.json`; built-in preset `sts2`.
- [ ] **Step 1: Failing tests** (spawn real subprocess `sys.executable -m limbex.backend --app-dir tmp`):
  `test_hello_first_line` (`protocol == 1`); `test_unknown_method` (error code `unknown_method`, same id);
  `test_bad_json` (`bad_request`, process still alive); `test_job_cancel` (test-only method `debug.sleep_job`
  enabled by env `LIMBEX_DEBUG=1` spawning a pool worker that sleeps 30 s → cancel → `job.done ok=false code
  cancelled` within 3 s); `test_eof_kills_workers` (start sleep job, close stdin → backend exits ≤ 5 s and the
  worker pid no longer exists); `test_config_roundtrip`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement: reader thread on stdin; handlers on a `ThreadPoolExecutor(4)`; single writer lock for
  stdout; all logging to `app_dir/backend.log`, never stdout. Write `docs/protocol.md` (methods, params, results).
- [ ] **Step 4:** `pytest tests/test_backend.py -v` → pass.
- [ ] **Step 5:** Commit `backend: JSON-lines protocol v1 server with jobs, cancel, lifetime`.

### Task 4: Scheduler (memory-aware, per-bundle units)

**Files:**
- Create: `limbex/backend/scheduler.py`
- Test: `tests/test_scheduler.py`

**Interfaces:**
- Produces: `estimate_mb(bundle_bytes:int) -> float` (= 95 + 29 × MB); `available_mb() -> float` (psutil not
  allowed: `/proc/meminfo` MemAvailable / Windows `GlobalMemoryStatusEx` via ctypes);
  `Scheduler(workers:int, budget_mb:float, limits:dict[str,int])` with `.run(jobs:list[Job], progress, cancelled)
  -> list[Result]`; `Result(job, ok, value|error, attempts)`. Limits keys: `decode`, `encode`, `audio`, `spine`.
- [ ] **Step 1: Failing tests** — `test_estimate` (`estimate_mb(327e6) ≈ 9578`); `test_admission_never_exceeds_budget`
  (fake executor records concurrent estimates; 20 jobs of 100 MB bundles, budget 8000 → max concurrent sum ≤ 8000);
  `test_giant_runs_alone` (one 400 MB job with budget 8000 → runs with nothing else in flight);
  `test_retry_once_alone_then_fail` (worker fn that raises `MemoryError` twice → result ok=False attempts=2,
  other jobs ok); `test_cancel_stops_admission`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement on `ProcessPoolExecutor(max_workers, mp_context=spawn, initializer=unity.use_cab_map)`;
  a `BrokenProcessPool` rebuilds the pool and retries the unit alone.
- [ ] **Step 4:** pass.
- [ ] **Step 5:** Commit `backend: memory-aware scheduler`.

### Task 5: Previews + GUI skin extraction

**Files:**
- Create: `limbex/preview.py`, `limbex/skin.py`
- Modify: `limbex/backend/server.py` (methods `preview.thumb`, `preview.anim`, `skin.status`, `skin.extract`)
- Test: `tests/test_preview.py` (unit: clip decoder on a captured synthetic `m_StreamedClip` dict), `tests/test_game.py`

**Interfaces:**
- Produces: `preview.clip_frames(clip:dict) -> list[(t, sprite_pathid, path_hash)]` (moved from prep_data);
  `preview.thumb(catalog, kind, key, size=256) -> str` (PNG path in `app_dir/previews/`);
  `preview.anim(catalog, kind, key) -> dict` `{"clips":[{"name","frames":[{"t","file","px","py","w","h"}]}]}`
  sorted by rank Default, Move, S1, S2, S3, Guard, Evade, Parrying, Damaged, Dead, others, `Recorded*` last;
  `skin.extract(catalog, game_dir, dst) -> dict` — writes `ui/<name>.png` for the 11 sprites
  (`back_frame, FormationPanel, FormationPanelBtn, FormationPanelBtn_hover, FormationPanelBtn_focused, sub-title,
  popup_inner_bg, checkbox, icon_check, tooltip_title, New_MainUI_PersonalityList_2_39`) and
  `fonts/Mikodacs.otf, fonts/Pretendard-Regular.ttf` located via the catalog (`Font` rows), returns missing names.
  `preview.thumb` / `preview.anim` replies carry `{"file":…}`; generation runs as a low-priority job and the reply
  arrives when done; frontend may issue many concurrently (cap 4 in flight on the backend).
- [ ] **Step 1: Failing tests** — `test_clip_frames_decodes_synthetic` (two keys → two tuples with clamped t ≥ 0,
  skipping ±inf); game: `test_skin_extract_finds_all` (missing == []); `test_anim_10813_s3_has_12_frames`.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** pass (unit + game).
- [ ] **Step 5:** Commit `engine: on-demand previews and GUI skin from the user's install`.

### Task 6: Export (plan/start, options, containers, manifest)

**Files:**
- Create: `limbex/export.py`
- Modify: `limbex/backend/server.py` (`export.plan`, `export.start`), `limbex/identities.py`/`extras.py` (accept
  out paths from layout), `limbex/unity.py` (PNG level per job args)
- Test: `tests/test_export.py`, `tests/test_game.py`

**Interfaces:**
- Produces: `Options` dataclass with spec defaults: `container="folder"|"zip"|"targz"`, `merged=True`,
  `layout="sinner"|"type"|"kind"|"original"`, `png="fast"`, `formats="original"|"converted"|"both"`,
  `spine_version="4.2.11"`, `keep_json=True`, `shared_deps=True`, `extras=False`, `collisions="rename"|"overwrite"|"skip"`,
  `manifest=True`, `contents: dict[kind, list[str]]`. `export.plan(catalog, selection:list[{kind,key}], opts) ->
  {"files":int,"by_group":{…},"collisions":int,"needs_converter":bool,"missing":[…]}`;
  `export.run(catalog, selection, opts, out_dir, scheduler, progress, cancelled) -> {"written":int,"skipped":int,
  "failed":[…],"manifest":path|None,"archive":path|None}`. Work in `out_dir/.limbex-partial-<job>`, then move/pack;
  on cancel the partial dir is removed. Manifest `limbex-manifest.json`: `{engine, created, options, items:[{kind,key,
  files:[{path, bundle, path_id, role}]}]}`.
- [ ] **Step 1: Failing tests** — `test_collision_rename` (existing `a.png` → new `a (2).png`, original untouched);
  `test_collision_skip`; `test_targz_and_zip_contain_same_paths`; `test_korean_output_dir` (tmp `내보내기/` works for
  folder+zip); `test_cancel_leaves_no_partial`; `test_stale_bundle` (sig changed since index → unit fails
  `stale_bundle`, others continue). Game: `test_export_12_sinners_no_identity_missing_poses`,
  `test_hanafuda_partner_is_references`, `test_wcorp_heathcliff_25_frames`, `test_ricardo_has_poses`,
  `test_base_does_not_leak`, `test_cutin_by_reference_ishmael_2080121` (26 files, no Canto 9 characters),
  `test_every_clip_sprite_exported`, `test_every_skel_reads_back`, `test_atlas_pages_exist`.
- [ ] **Step 2:** FAIL. **Step 3:** implement (identity planner from Task 1, scheduler from Task 4).
- [ ] **Step 4:** unit + game pass.
- [ ] **Step 5:** Commit `engine: export with containers, layouts, collisions, manifest`.

### Task 7: Dependencies — vgmstream audio, Spine converter status/fetch

**Files:**
- Create: `limbex/deps.py`
- Modify: `limbex/voice.py` (vgmstream backend; FMOD path only if `fmod_toolkit` importable and vgmstream absent,
  CLI only), `limbex/spine.py` (reuse pin; `find_converter` honours config `converter_path`), `pyproject.toml`
  (fmod_toolkit → optional extra `fmod`), `limbex/backend/server.py` (`deps.status`, `deps.fetch`, `deps.pick`)
- Test: `tests/test_deps.py`

**Interfaces:**
- Produces: `deps.status() -> {"vgmstream":{"path","version"}|None,"converter":{"path","source":"download|build|manual|wine"}|None}`;
  `deps.fetch_converter(consent:bool) -> path` (raises `ConsentRequired` with `spine.NOTICE` text if not consented);
  `voice.list_bank(bank) -> list[str]` and `voice.decode(bank, index, dst)` via `vgmstream-cli -S/-s -o`.
- [ ] **Step 1: Failing tests** — `test_checksum_mismatch_rejected` (monkeypatched download bytes → no file kept);
  `test_fetch_requires_consent`; game: `test_vgmstream_s3_3_matches_253_streams`.
- [ ] **Step 2–4:** FAIL → implement → pass. **Step 5:** Commit `deps: vgmstream audio, converter consent/fetch`.

### Task 8: Frontend core — process, IPC client, selftest

**Files:**
- Create: `app/CMakeLists.txt`, `app/src/main.c`, `app/src/ipc.c/.h`, `app/src/proc_win.c`, `app/src/proc_posix.c`,
  `app/src/proc.h`, `app/src/fsutf8.c/.h`
- Test: `app/selftest` mode (`limbex --selftest`) run by CTest

**Interfaces:**
- Produces: `proc_start(const char *const argv[], Proc *p)` (Windows: CreateProcessW, Job Object
  KILL_ON_JOB_CLOSE, CREATE_NO_WINDOW; POSIX: fork/exec, pipes) ; `proc_write_line`, `proc_alive`, `proc_kill`.
  `ipc_init(backend_argv)`, `int ipc_call(const char *method, cJSON *params, ipc_cb cb, void *ud)` (returns id),
  `ipc_poll()` (called each frame; dispatches replies/events from a reader-thread queue), `ipc_on_event(name, cb)`,
  auto-restart once on backend exit (`ipc_state()` → `IPC_UP|IPC_RESTARTING|IPC_DOWN`).
  `fs_read_all(const char *utf8path, int *len)` (`_wfopen` on Windows), `LoadTextureUtf8(path)`.
  Backend command resolution: next to exe `runtime/python(.exe) -m limbex.backend`; dev fallback env `LIMBEX_PYTHON`.
- [ ] **Step 1:** Write `--selftest`: start backend, expect hello within 10 s, `catalog.status` reply, `shutdown`,
  exit 0; print one line per check. **Step 2:** build fails (sources missing). **Step 3:** implement.
- [ ] **Step 4:** `cmake -S app -B build/app && cmake --build build/app && LIMBEX_PYTHON=.venv/bin/python
  build/app/limbex --selftest` → `selftest ok`.
- [ ] **Step 5:** Commit `app: process + IPC core with selftest`.

### Task 9: Frontend screens

**Files:**
- Create: `app/src/ui.c/.h` (skin, nine-slice, brush, fonts, widgets), `app/src/screen_main.c`,
  `app/src/screen_first.c`, `app/src/popup_export.c`, `app/src/popup_settings.c`, `app/src/overlay_diag.c`,
  `app/src/dialog_win.c`, `app/src/dialog_posix.c`, `app/assets/fallback/` (OFL Pretendard upstream release, pinned +
  sha256, fetched by CMake; licence file)
- Modify: `app/CMakeLists.txt`

**Interfaces:**
- Consumes: protocol methods from Tasks 2–7; skin files in `<app_dir>/skin/`.
- Produces: the approved prototype screen generalised: header = kinds from `catalog.kinds` (only available ones),
  facet toggles from the kind's facets, cards from `catalog.query`, inspector from `entity.detail` + `preview.anim`;
  thumbnails requested when a card becomes visible (prefetch next 2 rows); export bar + "⋯" button opening the
  advanced popup (all Options fields, presets dropdown, Save preset); settings (cache dir + sizes + clear, output
  dir with folder dialog, language EN/KR/JP, workers/memory auto|manual, converter status/fetch/pick, rescan);
  F1 overlay (env, paths, counts, backend pid/protocol, last 20 errors, Ctrl+C copies report); first-launch screen
  with fallback skin and real progress; HiDPI via `GetWindowScaleDPI`; font re-bake when new codepoints arrive.
- [ ] **Step 1:** Screenshot script `app/tools/shots.sh` (Xvfb) with demo states `LIMBEX_DEMO=first|main|kr|export|settings|diag`.
- [ ] **Step 2:** Implement screens. **Step 3:** shots + manual pass over keyboard (arrows, space, shift/ctrl,
  ctrl+A, esc, /), resize, Korean text, an actual export of 3 identities across 2 sinners to a Korean-named folder
  as ZIP; verify the files and manifest.
- [ ] **Step 4:** Commit `app: game-skinned main screen, export popup, settings, diagnostics, first launch`.

### Task 10: Packaging (Windows ZIP, Linux tarball)

**Files:**
- Create: `packaging/build.py`, `packaging/pins.json`, `packaging/THIRD_PARTY_NOTICES.md`, `packaging/README.txt`
- Test: `tests/test_packaging.py` (pins parse, every pin has sha256; build in `--dry-run` lists files)

**Interfaces:**
- Produces: `python packaging/build.py --target win64|linux64 --exe PATH [--out dist/]` →
  `dist/limbex-<ver>-win64.zip` = `limbex.exe`, `runtime/` (embeddable CPython 3.12.x + `python312._pth` listing
  `python312.zip`, `.`, `Lib/site-packages`, `app`, `import site`), `runtime/Lib/site-packages/` (wheels via
  `pip install --target --platform win_amd64 --only-binary=:all: --python-version 3.12`), `app/limbex/` (engine),
  `tools/vgmstream/` (release zip, pinned), `THIRD_PARTY_NOTICES.md`, `README.txt`. Linux: python-build-standalone
  `install_only` + same layout, `.tar.gz`. Build refuses if any file matches the forbidden list
  (`*.bank, *.bundle, __data, Mikodacs*, SCDream*, fmod*.dll, libfmod*, *spine-*`).
- [ ] **Step 1:** failing `test_packaging.py`. **Step 2:** implement. **Step 3:** build both locally; Linux: unpack to
  a tmp dir, `./limbex --selftest` → ok; run a packaged-backend export of one sinner and record time/PSS vs dev.
- [ ] **Step 4:** Commit `packaging: portable Windows ZIP and Linux tarball`.

### Task 11: CI

**Files:**
- Create: `.github/workflows/build.yml`

- [ ] **Step 1:** Jobs: `linux` (ubuntu-latest: pytest unit, build app, package, `--selftest` under xvfb-run),
  `windows` (windows-latest: MSVC build, package win64, unzip into `%TEMP%\한글 경로\`, run `limbex.exe --selftest`,
  run backend smoke `python -m limbex.backend` debug sleep job → close stdin → assert no `python.exe` children remain,
  upload ZIP artifact). No game data anywhere.
- [ ] **Step 2:** Validate locally with `actionlint` if available; otherwise mark "CI written, not yet run" — it runs
  once the user pushes to GitHub.
- [ ] **Step 3:** Commit `ci: Windows and Linux build + smoke tests`.

### Task 12: Benchmarks + validation report

**Files:**
- Create: `tools/bench.py`, `docs/validation-m1.md`

- [ ] **Step 1:** `tools/bench.py --scope one|sinner|all --workers 2,4,8 --budget 8000,16000 --runtime dev|packaged`
  → table of wall, peak PSS, files, bytes (cold = fresh app dir; warm = second run).
- [ ] **Step 2:** Run on this box; write `docs/validation-m1.md` with three columns: verified on Linux / verified on
  Windows CI (smoke only) / implemented, unverified. Include the game test results.
- [ ] **Step 3:** Commit `docs: m1 benchmarks and validation`.
