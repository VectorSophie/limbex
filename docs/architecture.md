# Architecture

limbex is two programs and a set of worker processes:

```
┌──────────────────────────┐   stdin/stdout, JSON lines    ┌────────────────────────────────────┐
│ limbex(.exe)  C, raylib  │ ────────────────────────────► │ python -m limbex.backend           │
│ window, input, drawing   │ ◄──────────────────────────── │ catalog (SQLite), config, jobs,    │
│ textures, fonts          │   replies + job events        │ memory budget, scheduler           │
└────────────┬─────────────┘                               └───────┬───────────────┬────────────┘
             │ reads PNG/JSON by path                              │ spawn          │ spawn
             ▼                                                     ▼               ▼
      data folder: previews/, skin/  ◄──── written by ──── preview workers    index / export workers
                                                            (2, kept warm)     (per job, budgeted)
                                                                   │               │
                                                                   └── UnityPy ────┴──► game bundles (read only)
```

The frontend knows nothing about Unity. It asks the backend for lists, details and files, draws what it gets,
and loads images straight from the data folder. The backend knows nothing about drawing. The same engine
(`limbex/`) also runs the command-line exporter, so window, backend and command line share every extraction
rule.

## Why this stack

**C and raylib for the window.** Three throwaway prototypes of the same screen were built first: egui (Rust,
~13 MB), Slint (Rust, ~45 MB) and raygui/raylib (C, ~1.5 MB). The look we wanted is drawn from the game's own
interface sprites and fonts, read from the user's install at run time: nine-slice panels, brush-stroke headers,
the game's typefaces at several sizes and three scripts. A retained-mode widget toolkit fights that; an
immediate-mode drawing library with textures and fonts does it directly. raylib also gives a single small native
executable with no runtime, which matters for a portable ZIP. The cost is that every widget (text fields,
wrapping, scrolling, HiDPI scaling) is our own code; the whole window is about 2,500 lines of C.

**Python and UnityPy for the assets.** Reading Unity bundles correctly (serialized type trees, compressed
blocks, texture formats like ASTC/ETC/BC, Sprites packed into atlases, AnimationClips, Timeline assets, external
references between bundles) is a large, version-sensitive job. UnityPy does it, is MIT-licensed, and its type
trees give every MonoBehaviour field by name, which is what reference-following needs. Python also has the
image and archive libraries the exporter needs. Speed-critical parts (texture decoding, LZ4) are native
extensions inside UnityPy's dependencies.

**A persistent backend over JSON lines.** The window must never block on extraction, and a crash in decoding
one malformed bundle must not take the window down. A separate process gives both, and stdin/stdout JSON lines
is the simplest IPC that works identically on Windows and Linux, needs no ports or sockets, and dies with the
parent. The protocol is versioned and documented in [protocol.md](protocol.md).

**Processes, not threads, for the heavy work.** UnityPy is pure Python around native decoders; the GIL makes
threads useless for parallel decoding, and a bundle's memory is only reliably returned to the OS when its process
exits or is trimmed. Workers are `spawn`ed (never `fork`ed) so behaviour is the same on every platform.

**SQLite for the catalog.** The index is ~840,000 object rows plus entities, facets and preview records. It must
survive crashes mid-scan, update per bundle, and answer filtered queries instantly. SQLite does all three in one
file with no server. Only the backend opens it (behind one lock), and each bundle's rows are replaced in a single
transaction, so a crash mid-rescan leaves the previous rows of unfinished bundles intact.

**External tools where licences require it.** Spine conversion uses wang606's SpineSkeletonDataConverter, which
is PolyForm Noncommercial: limbex never bundles it, offers to download the author's pinned release after showing
the licence, and checks its SHA-256. Audio decoding uses vgmstream (ISC), bundled. FMOD's libraries are never
shipped. See [spine.md](spine.md).

## Source layout

| Path | What |
|---|---|
| `app/src/` | the window: `app.c` state and IPC glue, `screen_*.c` screens, `popup_*.c` dialogs, `ui.c` widgets and scaling, `ipc.c` backend process, `proc_*.c` / `dialog_*.c` / `fsutf8.c` platform layers |
| `limbex/backend/` | the backend: `server.py` protocol methods, `jobs.py` cancellable jobs, `scheduler.py` memory budget and worker pools, `lifetime.py` process lifetime |
| `limbex/catalog.py`, `index.py`, `bundlehead.py` | indexing: metadata-only bundle scan, the SQLite catalog |
| `limbex/kinds/` | content categories: one module per kind (`identity.py`, `ego.py`, `enemy.py`, …) behind one interface |
| `limbex/identities.py`, `rigs.py`, `spine.py` | identity export rules, layered Spine rigs, conversion and validation |
| `limbex/timeline.py`, `animset.py`, `preview.py`, `render.py` | animation: Timeline reading, actions and branches, preview data, frame assembly |
| `limbex/particles.py` | raw particle-system export |
| `limbex/curated/` | hand-written labels for animation variants and E.G.O→Abnormality links (JSON, no game data) |
| `limbex/voice.py`, `ui.py`, `extras.py`, `__main__.py` | command-line exporter steps |
| `packaging/` | portable package builder, pins, smoke test, Windows build script |
| `tests/` | unit tests, game-backed regression tests (`-m game`), MegaDot harness |
| `tools/` | benchmark script; Spine converter as a submodule (source builds) |

## Content categories

Every category is a module in `limbex/kinds/` with the same functions: `entities()` builds the browsable list
from the game's static data, localization and the catalog; `facets()` gives filter values; `plan()` turns a
selection into work units for the scheduler; `thumb_source()` and `anim_sources()` point previews at the right
objects. The backend and window handle every kind the same way, so a new category is a new module, not a change
to the window. [CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-content-category) walks through one.

## Jobs, the scheduler and the memory budget

Long operations (rescan, export, converter download) are jobs: the request returns a job id at once, progress
arrives as events, and `job.cancel` stops it between work units. Work is cut into units of one bundle each, so a
bundle is decoded once however many entities it serves.

```mermaid
flowchart LR
    J[job: export / rescan] -->|one unit per bundle| Q[queue]
    Q --> A{estimate fits in<br/>free budget?}
    A -- yes --> R[reserve estimate] --> W[worker runs unit] --> G[gc + malloc_trim] --> F[release reservation]
    A -- "no, others running" --> Q
    A -- "no, larger than the whole budget" --> M{machine's free<br/>memory covers it?}
    M -- yes --> S[run alone, warn] --> F
    M -- no --> X[fail with how much it needs]
    W -- crashed --> T[retry once, alone]
    L[(budget ledger)] -.- R
    P[preview workers, backend, window] -.fixed reservations.- L
```

All work draws on one memory ledger. Each unit has an estimated peak, from its bundle size and the size of the
bundles it references (see [performance.md](performance.md#memory-estimates)); the scheduler starts units while
their estimates fit, and gives memory back as they finish. Preview workers, the backend and the window hold
fixed reservations in the same ledger, so an export started while previews are warm can't overshoot. A unit that
fails is retried once, alone; a crashed worker pool is replaced.

## Interactive work: who waits for what

The window must answer within a frame whatever else runs, so interactive work never shares a queue with bulk work,
and the backend process never parses a bundle itself (UnityPy's native parsing holds Python's interpreter lock for
long stretches: before 0.5 a map thumbnail built in a request thread held an entity's details for 4 s).

```mermaid
flowchart LR
    W[window] -->|catalog.query, entity.detail| T[request threads]
    T --> C[(catalog SQLite, WAL)]
    W -->|preview.thumb| TT[thumbnail threads]
    W -->|preview.anim| T
    TT & T -->|cache hit| C
    TT & T -->|miss| PQ{{priority queue}}
    PQ -->|selected entity first; thumbnails newest first;<br/>a queued selection dropped when a newer one comes| PW[2 preview workers<br/>last bundle kept open]
    PW -->|own read connection| C
    W -.->|PNG paths| D[decode thread] -.->|images| U[upload in frame budget<br/>GPU texture LRU]
    J[jobs: rescan, export] --> S[scheduler + memory ledger] --> XW[job workers]
    J -->|entities changed| RB[rebuild child process<br/>one transaction]
    RB --> C
```

- **Queries** are lean: the grid's rows carry key, names, rank and facet values, never entity data (the inspector
  asks for one entity at a time). At about 10,000 rows per category one list is cheaper than paging, and grouping and
  section counts need every row's facets. Search is a substring match over lowercased names and labels, which suits
  Hangul and kana without a tokenizer at this size. A reply older than the newest query is dropped.
- **Previews** run in two preview workers, with a priority queue in front of them: the inspected entity's build
  goes first, thumbnails go newest first (the cards on screen now before ones scrolled past), and a still-queued
  build for an entity the user left is dropped. A build already running finishes (stopping it would kill the worker
  and the bundle it keeps open) while the other worker takes the new selection.
- **Textures** are decoded on a thread; the window thread only uploads, within a few milliseconds per frame, the most
  recently drawn first. GPU memory is bounded (least recently drawn textures go first).
- **Startup:** a warm launch shows the existing catalog as soon as the backend answers, then checks for game updates
  in the background (the rescan) and reloads the grid only if entities changed.

## Incremental reconstruction and the first launch

Entities are derived data, rebuilt from three kinds of input, and limbex records which inputs each category used:

```mermaid
flowchart LR
    B[(bundles)] -->|scan| A[(asset index)]
    B -.->|changed / removed / added rows| D[(delta)]
    I[install files: localization, StoryData, sound banks] --> K
    A -->|recorded queries| K[category build]
    S[static tables, content-hashed] --> K
    K2[categories it reads] --> K
    K --> E[(entities, facets)]
    E --> EV[event facet pass]
    E & EV -->|one transaction| P[published catalog]
```

- **Recording.** While a category builds, the catalog it sees records every asset query it makes, the static tables
  it reads (with a hash of each file's content: one bundle holds many tables, so a repacked bundle isn't a changed
  table), its localization tables and declared install files, and the other categories it reads.
- **The change record.** The scan keeps what each changed, removed and added bundle held, before and after
  (`delta`), until the next publish consumes it, so an interrupted update still knows what to redo.
- **What rebuilds.** A category whose recorded queries match a changed row, whose static files changed content, whose
  install inputs changed, or that reads a category being rebuilt; every category when limbex itself changed. Event
  facets are a separate pass over all entries, so a stage-table change needn't rebuild every tab.
- **Publishing.** Rebuilt categories, event facets, dependency records and the cleared change record commit in one
  transaction; the window keeps reading the previous catalog until then (write-ahead log). Previews are keyed by
  their bundles' signatures, so unaffected ones survive; the window forgets only the rebuilt tabs' kept cards, and
  selections stay.
- **First launch.** The shared prerequisite is the bundle index: every category queries assets across all bundles, so
  it must be complete. After it, categories build one by one and each commits as it finishes; the tab the user opens
  goes next, after the categories it reads (`AFTER`), and tabs show building, waiting for a category, or queued.
- **Bulk work yields.** Entity rebuilds and exports run in child processes at a lower OS priority; a cancel stops the
  scheduler's running units at once, so nothing writes after it.

## Caches and what invalidates them

| Layer | Where | Valid while | Invalidated by |
|---|---|---|---|
| Bundle index (assets, containers, dependencies) | `catalog.sqlite`: `bundle`, `asset`, `cab`, `dep` | a bundle's size and mtime are unchanged | that bundle changing or disappearing (only it is re-read); a new scanner version (all) |
| Entities and facets | `catalog.sqlite`: `entity`, `facet`; dependency records in `entity_dep`; changes in `delta` | a category's recorded inputs are unchanged (above) | its inputs changing: that category (and those reading it) rebuild in a child process; event facets recomputed; one transaction |
| Derived values from bundles | `catalog.sqlite`: `memo` (story Spine detection) | its bundles' signatures hold | a bundle changing |
| Static data and localization | read during a rebuild only (shared tables load once per rebuild) | — | — |
| Subtitles and the voice clip index | backend memory; the clip index also as a file in the app folder | the backend session / the banks' signature | an entity rebuild; a changed bank |
| Thumbnails and animation previews | `previews/<kind>/<key>/`, rows in `catalog.sqlite`: `preview` | the source bundles' signatures match and the preview format version (`preview.VERSION`) is current | a source bundle changing; a format bump. Settings > Cache clears them |
| Decoded preview audio | `previews/audio/` | the clip exists | Settings > Cache |
| Open bundles | each preview worker keeps its last bundle | 90 s idle | idle timeout, a heavy job (exports and rescans reclaim the memory), a bundle change |
| GPU textures | the window | 384 MB, least recently drawn evicted | — |

Upgrading from 0.4 or an earlier 0.5 build needs nothing: the catalog gains an index and write-ahead logging on
first open, the missing input signature triggers one background rebuild, and previews of the same format version
are reused.

## Process lifetime

No limbex process may outlive the window, and none may die while its parent lives. Three mechanisms, each
covering the others' gaps:

```mermaid
sequenceDiagram
    participant W as window
    participant B as backend
    participant P as worker
    W->>B: spawn (Windows: inside a kill-on-close Job Object)
    B->>P: spawn through worker_init
    P->>P: watchdog thread: wait for the parent to go away
    alt window closes normally
        W->>B: close stdin
        B->>P: kill workers, then exit
    else window or backend killed outright
        B--xB: gone
        P->>P: watchdog sees re-parenting / parent handle signalled
        P->>P: exit within ~0.5 s
    end
```

1. **stdin closes → the backend exits.** It kills its workers first.
2. **Workers watch their parent.** Every pool in limbex starts its processes through one initializer
   (`lifetime.worker_init`) that runs a small watchdog thread: on Linux and macOS it notices re-parenting, on
   Windows it waits on a handle to the parent. A backend killed outright (crash, task manager, `kill -9`) takes
   its workers with it within half a second.
3. **Windows Job Object.** The window puts the backend in a job with kill-on-close, inherited by workers.

An earlier version used Linux's `PR_SET_PDEATHSIG`. It turned out to be tied to the *thread* that spawned a
worker, not the process: a worker spawned from a job thread was killed as soon as that job finished, while the
backend lived on. And a plain pool in the indexer that skipped the initializer left 127 scan workers (55 GB of
memory) running for three days after a backend was killed. Both are now regression tests: workers survive the
thread that spawned them, die with a killed parent, die with a crashed backend, and every pool in the source tree
must use the initializer.

## Packaging

The portable packages are built by `packaging/build.py` from pinned, checksummed downloads:

```
limbex.exe / limbex     the window (raylib, cJSON linked in)
limbex-cli(.cmd)        command-line exporter
runtime/                CPython 3.12 (embeddable on Windows, python-build-standalone on Linux) + pinned wheels
app/limbex/             the engine source
tools/vgmstream/        audio decoder
assets/fallback/        OFL font used until the game's fonts are copied
licenses/, THIRD_PARTY_NOTICES.md, README.txt
```

The backend starts with `python -I`: no `PYTHON*` environment variables, no user site-packages and no current
directory on `sys.path`, so a stray `json.py` next to the package can't be imported. The build refuses to package
anything that looks like game data (bundles, sound banks, the game's font names, FMOD libraries), and on Windows
refuses if any DLL the package needs is missing. `packaging/smoke.py` then runs the packaged backend: imports,
the curated metadata, a spawned worker, and that closing stdin leaves no process behind.

Windows packages are built with `packaging/windows/build.ps1` on a Windows machine: MSVC build of the window, the
unit suite, a wheel install outside the checkout, the package, and smoke tests from paths with Korean and Japanese
characters.

## Testing

| Suite | Needs | What it covers |
|---|---|---|
| `pytest tests` | nothing | protocol, scheduler and budget, lifetime, catalog and incremental rescans, timeline reading and branch rules, curated labels, frame assembly, export formats, packaging rules |
| `pytest -m game tests` | your install (`LIMBEX_GAME`, `LIMBEX_CACHE`) | regression cases against real data: ownership of shared sprites, every Spine skeleton converting and reading back, layered rigs, alternate forms, mutually exclusive branches, E.G.O views and bullets, renderer placement, animation exports, preview/export pixel identity, enemies/abnormalities/audio/story kinds |
| `tests/test_megadot.py` | the above + a local MegaDot and spine-godot | exported skeletons loading in Slay the Spire 2's engine: the Hanafuda repro and the whole roster |
| `limbex --selftest` | the built window | handshake, protocol, backend crash → restart, shutdown |
| `packaging/smoke.py` | a built package | the bundled runtime end to end |

The game-backed tests never store game data: they read the install at test time and write into temporary
folders. Their assertions are about structure (counts, references, positions, pixel equality between two of our
own outputs), not stored copies of game assets.

## Protocol

Request/reply over JSON lines with a protocol version, out-of-order replies matched by id, and job events. The
method list and error codes are in [protocol.md](protocol.md).
