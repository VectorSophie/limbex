# limbex app — design

Date: 2026-12-15. Status: approved direction (raylib frontend, persistent Python backend over JSON IPC, portable
distribution on embeddable Python). First milestone: identities end-to-end.

## Intent

limbex grows from a CLI that exports one sinner for Slay the Spire 2 modding into a general Limbus Company asset
workbench for players, artists, modders and archivists: find anything in your own install, see it (art, battle
animation, later audio), export exactly what you picked in the shape you want. It should feel like a tool that
belongs to the game, not a generic dashboard. Personal-use tool; never redistributes Project Moon's data.

## Goals

- One native window (`limbex.exe` / `limbex`) that finds the install by itself, is usable within seconds of the
  essential index being ready, and exports selected entities with real progress and cancellation.
- Keep the approved prototype's look: the game's own UI sprites and fonts (read from the user's install at runtime),
  bronze/cream structure, crimson (#980000) secondary, orange only for selection/focus and 000 rarity.
- Main screen stays clean; full control lives one click away (advanced export popup, F1 diagnostics, settings).
- Frontend, backend and CLI stay independent: the CLI and the backend share the engine; the frontend knows nothing
  about Unity.
- Categories (identities first; then E.G.O, enemies, Abnormalities, NPCs/story, audio, illustrations/backgrounds,
  UI/extras, standalone conversion) plug in on the backend without frontend rewrites; one export can mix them.
- Portable Windows ZIP and native Linux build; Windows CI builds and smoke-tests the real package.

## Non-goals (for now)

- Spine runtime playback (licence), FMOD playback/decoding in the package (licence), a Spine editor.
- A single-file executable. Auto-update. macOS packaging (should mostly work from source, untested).
- Enterprise concerns: multi-user, servers, telemetry.

## Anti-goals

- Shipping any Project Moon asset, font, extracted output or proprietary fixture — in releases, the repo, CI caches
  or tests. Shipping Spine runtimes or FMOD libraries.
- Showing invented numbers, fake status, tabs for features that don't exist, or technical noise on the main screen.
- Fixing a weird character by adding another filename exception instead of following references.
- Claiming something works (e.g. on Windows) because it compiled.

## Architecture

```
limbex.exe (C, raylib)  ── stdin/stdout JSON lines, protocol v1 ──  python -m limbex.backend
   window, input, drawing                                             catalog (SQLite), scheduler,
   texture/font cache                                                 extract/convert/export workers
   reads cache files by path  ◄──────── shared cache dir ──────────►  writes thumbs/anim/ui/fonts
                                                                     python -m limbex  (CLI, same engine)
```

- **Engine** (`limbex/`): existing modules (index, identities, extras, voice, spine, unity, paths) refactored behind
  a category registry. Pure functions + worker entry points; no printing, no prompts (callbacks instead).
- **Backend** (`limbex/backend/`): long-lived process; owns the catalog, config, job scheduler and worker pool;
  speaks the protocol. One process, request handlers run on a small thread pool, heavy work in worker processes.
- **CLI** (`limbex/__main__.py`): unchanged behaviour, rebuilt on the same engine calls.
- **Frontend** (`app/`, C): raylib 5.5, cJSON (MIT, pinned via FetchContent), platform layer (`proc_*.c` for the
  child process and pipes, `dialog_*.c` for the folder picker, UTF-8 file I/O). Draws only from data the backend sent
  and files in the cache dir.

### Protocol v1 (JSON lines, UTF-8)

- Request: `{"v":1,"id":7,"method":"catalog.query","params":{...}}`
- Reply: `{"id":7,"result":{...}}` or `{"id":7,"error":{"code":"game_not_found","message":"…","detail":{...}}}`
  (`message` is user-facing text; `code` is stable for the frontend to branch on.)
- Event (no id): `{"event":"job.progress","job":"j3","stage":"poses","done":12,"total":40,"note":"10813"}`
- Backend says first: `{"event":"hello","protocol":1,"engine":"0.2.0","pid":1234}`. Frontend refuses a different
  major protocol with a clear message.
- Methods (milestone 1): `env.detect`, `env.set`, `env.rescan`, `catalog.status`, `catalog.kinds`,
  `catalog.query`, `entity.detail`, `preview.thumb`, `preview.anim`, `export.plan`, `export.start`, `job.cancel`,
  `config.get`, `config.set`, `preset.list/save/delete`, `cache.info`, `cache.clear`, `deps.status`,
  `deps.fetch`, `shutdown`.
- Long operations return a job id immediately and report through `job.progress`, `job.log`, `job.done`
  (`{"ok":false,"error":{...}}` on failure). `job.cancel` is honoured between work units and kills in-flight
  workers if they don't stop within 2 s.
- Recovery: if the backend exits, the frontend shows "engine stopped — restarting", restarts it once
  automatically, re-sends state (env, selection is frontend-owned), and marks running jobs failed (never "done").

### Process lifetime

- Windows: the frontend puts the backend in a Job Object with `KILL_ON_JOB_CLOSE`; workers inherit it, so closing
  or killing limbex.exe kills every extraction worker.
- Linux: backend and workers set `PR_SET_PDEATHSIG` (backend → SIGTERM when frontend dies; workers when backend
  dies); backend also exits on stdin EOF after terminating its pool.
- Multiprocessing uses `spawn` everywhere (Windows default; set explicitly on Linux for parity), with
  `multiprocessing.set_executable(<bundled python>)` in the package. Verified on Windows CI, not assumed.

### Catalog

SQLite (stdlib `sqlite3`) in the cache dir. Tables:

- `bundle(path, size, mtime, sig)` — one row per cache bundle / install asset file; drives incremental reindex.
- `asset(bundle, path_id, type, name, container)` — physical objects (today's assets.tsv).
- `entity(kind, key, name_en, name_kr, name_jp, sort, thumb_ref, data_json)` — semantic things: an identity, an
  E.G.O, an enemy… `kind` comes from a registry; `data_json` holds kind-specific fields.
- `facet(kind, key, facet, value, label_en, label_kr, source)` — grouping/filter values (sinner, season,
  association, trait, canto, rarity…). `source` is `game` (static data/localize) or `curated` (our tables); the
  UI shows curated values as such and never presents an inference as the game's.
- `link(kind, key, bundle, path_id, role)` — entity → physical asset with role `owns`, `references`
  (used by its animations but belongs to someone else, e.g. Hanafuda's partner), or `shares_bundle`.
- `preview(kind, key, what, file, sig)` — cached thumbnail/animation files and the bundle signature they came from.

Incremental: a game update changes some bundles' size/mtime → only those are rescanned; previews whose `sig` no
longer matches are dropped lazily. Static data/localize changes rebuild entities (cheap, < 2 s).

### Categories (registry)

Each kind is one engine module with the same small interface:

```python
KIND = "identity"
def entities(db, static, loc) -> iterable[Entity]          # from game metadata
def facets(entity) -> list[Facet]
def contents(entity) -> list[ContentGroup]                  # e.g. poses, skill_icons, portraits, fx, spine
def plan(db, entity, options) -> list[Job]                  # what an export of it produces
def thumb_source(db, entity) -> AssetRef | None
def anim_source(db, entity) -> AssetRef | None
```

The frontend renders any kind with the same screen: header kinds (only ones the backend reports as available),
facet groupings from `catalog.kinds`, cards from `catalog.query`, inspector from `entity.detail` (fields + content
groups + optional animation). Selection is a list of `{kind,key}` plus per-kind content toggles, so mixed exports
are a list, not a special case. Milestone 1 ships `identity`; the next kinds reuse it.

### Export

`export.plan` returns the file list summary (counts per content group, collisions, missing dependencies,
converter needed?) before anything is written; `export.start` runs it. Options (persisted; presets saved by name):

- container: folder / ZIP / tar.gz; one archive per entity or merged
- layout: by sinner/identity/type (default), by type, by kind, original game paths
- PNG: fast (default, zlib 1) / balanced (6) / small (9) — all lossless
- formats: original (PNG, Spine .json/.atlas), converted (.skel), both
- Spine: target version (4.2.11 default for now), keep the source json
- shared: include shared dependencies (atlas pages etc.) / shared UI kit and extras (off by default)
- collisions: rename / overwrite / skip; never silently drop
- manifest: JSON with every file, source bundle + path id, role (owns/references), engine version
- StS2 preset: .skel 4.2.11 + layout the mod expects; not the default.

### Scheduler (performance)

- Jobs are grouped by bundle so each bundle is decoded once per export.
- Memory-aware admission: estimate = 95 MB + 29 × bundle MB (measured); budget = min(config, 60% of available
  RAM); giant bundles run alone; worker count adapts (≤ cores−1). Separate limits for bundle decode, PNG encode,
  audio (vgmstream) and Spine conversion; archive writing streams on its own thread.
- Worker crash/MemoryError → retry once alone; then fail that unit with a reason and keep going.
- Reference-based resolution from the root object (identities' prefab, E.G.O cut-in container) — no whole-bundle
  dumps; whole-bundle only as a reported fallback.
- Benchmarks (dev and packaged): one identity, one sinner, all 12 sinners; cold/warm; 2/4/8 workers and 8/16 GB
  budgets; wall time, peak PSS, files, bytes.

### First launch (progressive)

1. Window opens immediately with the plain fallback skin (bundled OFL font, no game art) and "Finding Limbus
   Company…". `env.detect`: Steam libraries → install → Unity cache → languages; missing → one clear action
   (pick folder / "open the game once so it downloads its data").
2. Essential index: scan bundles (parallel, incremental) → static data + localize → entities. Progress shown with
   real counts. Then extract the GUI skin (≈11 UI sprites + Mikodacs/Pretendard) from the install into the cache;
   the window re-skins to the game look.
3. Usable: grid shows names immediately; thumbnails/animation frames are produced on demand when cards scroll into
   view or an identity is inspected, with low-priority prefetch of nearby cards; all cached on disk.

### Settings and diagnostics

- Settings popup: cache location (move/clear, with sizes), output folder, language (EN/KR/JP labels), worker/memory
  budget (auto by default), Spine converter (status, fetch, pick an exe), rescan.
- F1 diagnostics: environment, paths, counts, backend pid/protocol, last errors, copy-to-clipboard report.
- Missing things are fixed where they're noticed (e.g. Export with .skel → converter consent dialog).

### Dependencies

- Python: official embeddable CPython 3.12 (Windows) / python-build-standalone (Linux), pinned + sha256.
  Wheels: UnityPy and its native deps, Pillow; `fmod_toolkit`/pyfmodex excluded from the package (they bundle FMOD).
- vgmstream-cli (ISC) bundled for audio (bit-identical FADPCM vs FMOD, Vorbis within rounding; finds 1,610 clips
  FMOD missed). Pinned release + sha256.
- Spine converter: pinned v3.8 release download with sha256 and the PolyForm Noncommercial notice, on first
  conversion request; source build of the pinned tag on Linux (cmake + C++20); manual exe selection; Wine only as a
  last resort. Original-format export never needs it.
- THIRD_PARTY_NOTICES in every package (raylib zlib, cJSON MIT, CPython PSF, UnityPy MIT, Pillow HPND, vgmstream
  ISC, fallback font OFL, …).

### Platform details to verify (not assume)

- HiDPI: `FLAG_WINDOW_HIGHDPI`, UI scale from `GetWindowScaleDPI`, fonts baked at scale.
- Korean input: GLFW delivers committed IME characters (no preedit display) — check on Windows with MS IME;
  document the limitation.
- Unicode paths: Windows file I/O through `_wfopen`/`CreateFileW` (raylib's `fopen` is not UTF-8 on Windows) — load
  textures via memory; backend paths are `str` end to end; test with a Korean-named output folder.
- Folder dialog: Windows `IFileOpenDialog` (FOS_PICKFOLDERS); Linux `zenity`/`kdialog` if present, else a path field.

### Validation

- Unit tests (no game data): protocol, scheduler admission, config/presets, planners on synthetic rows, path
  handling.
- Game tests (`pytest -m game`, need `LIMBEX_GAME`/`LIMBEX_CACHE`; never in Git/CI): all 12 sinners export with
  zero identities missing poses; regression cases Hanafuda (partner sprites = `references`), Cassetti, Le Rouge,
  Ricardo, WCorp Heathcliff (25 frames on a Kurokumo-named sheet), Base not leaking, skeleton default-skin,
  external bundle dependencies, misspelled ids, unmatched story voice; every exported .skel reads back; every atlas
  page referenced exists; every sprite an identity's clips use is exported (owned or referenced).
- Frontend: `--selftest` (headless: start backend, handshake, detect, query) used by CI; screenshots under Xvfb.
- Windows CI (GitHub Actions `windows-latest`): build exe, assemble ZIP, run `--selftest` and a backend smoke test
  (spawn pool, cancel, shutdown leaves no processes). Real-game testing on Windows is manual and reported as such.

## Decided by the user

raylib frontend; persistent Python backend over versioned JSON IPC; portable ZIP on embeddable Python; native Linux
build; keep the prototype's visual direction (game sprites/fonts, bronze + crimson); advanced export popup beside
Export; presets + remembered preferences; StS2 as an optional preset; progressive first launch; diagnostics behind
F1/settings; identities first but category-agnostic design; mixed-category exports eventually; vgmstream for audio;
pinned, checksummed converter download with notice + source-build fallback + manual pick; ship no Project Moon data.

## Left to the builder (calls I made; open to correction)

SQLite catalog; cJSON; spawn start method everywhere; Python 3.12; the memory estimate formula; the fallback skin
font (an OFL Hangul font, e.g. Pretendard's upstream release is OFL — bundling the upstream copy is allowed, the
game's copy is not); repo layout `app/` (C) + `limbex/` (Python) + `packaging/`; protocol method names.
