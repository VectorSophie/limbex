# Configuration

limbex runs without configuration: it finds the game, picks worker counts and a memory budget from the machine,
and writes to your Desktop. Everything below is for when those defaults don't fit.

There is one settings store, `config.json` in limbex's data folder, edited through the SETTINGS panel and the
export options (**···**). Environment variables and command-line arguments only decide *where* that data folder
is, plus a few developer switches.

## Precedence

| Setting | Decided by, first match wins |
|---|---|
| Data folder | `LIMBEX_APPDIR` → `portable.txt` beside the executable (→ `./data`) → the per-user default; then a folder chosen with SETTINGS → Move (recorded in the default folder's `config.json`) |
| Game and download cache | folder chosen in SETTINGS (or on the first-run screen) → automatic detection |
| Everything else | `config.json` → built-in default |
| Command-line exporter | its own arguments (`--game`, `--cache`, `--out`, `--jobs`, `--png`…) → automatic detection / defaults; it doesn't read `config.json` |

## Settings

| Setting | Where | Default | `config.json` key |
|---|---|---|---|
| Game folder | SETTINGS → GAME | detected | `game_dir` |
| Game data (download cache) folder | SETTINGS → GAME | detected | `cache_dir` |
| Output folder | SETTINGS → OUTPUT, or click the path in the export bar | `Desktop/LimbusExtract` | `output_dir` |
| Language | SETTINGS → OUTPUT | English | `lang` (`en`, `kr`, `jp`) |
| Worker processes | SETTINGS → PERFORMANCE | logical CPUs − 1 (at most 61 on Windows) | `workers` (`auto` or a number) |
| Memory budget | SETTINGS → PERFORMANCE | auto: 60 % of available memory, re-read before each index or export | `memory_mb` (`auto` or MB: 2, 4, 8, 16, 32 GB) |
| Spine converter | SETTINGS → SPINE CONVERTER: Get… (download) or Pick… | none | `converter_path` for a picked one |
| Card art | CARD ART switch / inspector | Uptie 3 | `card_art` |
| Export options | export bar and **···** | see below | `export` |

Export options (remembered after every export; presets save a named copy in `presets/`):

| Option | Values | Default |
|---|---|---|
| Container | folder, ZIP, tar.gz | folder |
| Archives | one archive, or one per top-level folder | one |
| Folder layout | by sinner, by category then sinner, flat | by sinner |
| PNG compression | fast, balanced, smallest (all lossless) | fast |
| Spine | original `.json`, converted `.skel`, both; `.skel` version; keep `.json` | original |
| Animations | 12 / 24 / 30 / 60 fps; 50 / 100 / 200 %; PNG frames, sprite sheet, WebP, GIF | 30 fps, 100 %, PNG frames |
| Existing files | keep both, replace, skip | keep both |
| Shared Spine pages from other bundles | on / off | on |
| Manifest | on / off | on |
| Contents | per category, the checkboxes in the export bar | the category's defaults |

### Memory budget and workers

The budget covers everything limbex runs at once: the window, the backend, preview workers, indexing and export
workers. Each unit of work reserves its estimated peak before it starts and returns it when done, so concurrent
work can't add up past the budget the way separate per-part limits would. Estimates are estimates (1.0–1.4× the
measured peak for heavy units), and a unit bigger than the whole budget is allowed to exceed it: it runs alone,
and only if the machine's free memory covers it; otherwise it fails with how much it needs.

With the automatic budget, each index or export first releases idle preview workers and re-reads available memory
(limbex's own running processes are counted once, as already in use). If even the smallest remaining step can't
fit, the job pauses and the window shows "Waiting for memory" with what the step needs and what is available; it
continues when memory frees up, or can be cancelled. An explicit limit in SETTINGS → PERFORMANCE → Memory replaces
the automatic one (for example 2 GB on a machine that must stay responsive, or more to let limbex use memory the
system reports as busy). Under a container or
cgroup v2 memory limit, "available" means the limit. More workers help only while the budget has room for them;
[performance.md](performance.md) shows the trade-off.

## Where limbex keeps its data

| Platform | Default data folder |
|---|---|
| Windows | `%LOCALAPPDATA%\limbex` |
| Linux | `$XDG_CACHE_HOME/limbex`, else `~/.cache/limbex` |
| macOS (from source, unverified) | `~/.cache/limbex` |

SETTINGS → DATA AND CACHE shows the folder and the size of each part, clears previews, and moves the whole folder
(applied at the next start). Deleting the folder resets limbex completely; the next start indexes again.

### Portable mode

Put an empty file named `portable.txt` next to `limbex.exe` (or `limbex`) and all of limbex's data goes into a
`data` folder beside it: catalog, previews, interface resources, settings, logs and a downloaded converter.
Combined with explicit game folders this runs entirely from one folder, for example on an external drive.

### What is in it

| Part | Contents | Size (measured) | Created | Reused until | Rebuild / delete |
|---|---|---|---|---|---|
| `catalog.sqlite` | index of every asset bundle (objects, names, containers, references, signatures) and of every browsable entity | ~280 MB for the full game | first launch | a bundle's size or modification time changes: only that bundle is re-read; removed bundles are dropped; a new limbex catalog schema re-indexes everything | SETTINGS → Rescan; deleting it re-indexes on the next start |
| `previews/<kind>/<key>/` | card thumbnails, animation data and the sprite images previews use | 1–30 MB per entity opened; grows with use (2.3 GB after opening most of the game) | when a card is shown or opened | any bundle the preview came from changes, or a new limbex version changes the preview format | SETTINGS → Clear previews, or delete the folder |
| `skin/` | a few of the game's interface sprites and its fonts, copied from your install for the window's look | ~8 MB | first launch, after indexing | files missing (re-copied) | delete the folder; the window uses its built-in fallback until re-copied |
| `tools/` | the Spine converter, if you let limbex download it | ~3 MB | when you accept the download | — | delete it; SETTINGS → Get… downloads it again |
| `config.json`, `presets/` | settings and export presets | a few KB | first change | — | delete to reset settings |
| `backend.log` | the backend's log (errors, job summaries) | small | every start | — | safe to delete |

The game's own files are only read, never modified.

### Temporary data

- **Exports** are written into `.limbex-partial-<job>` inside the output folder and moved into place when done.
  Cancelling or a failure removes it; a crash can leave it behind, and the next export of the same job id
  replaces it. It is always safe to delete.
- **Animation and particle exports** write intermediate sprite images to the system temporary folder
  (`%TEMP%`, or `$TMPDIR` / `/tmp`) and remove them when each entity finishes. Point `TEMP` / `TMPDIR` elsewhere to
  move it.
- **Spine conversion** uses short ASCII-named temporary files (the converter can't open non-ASCII paths) in the
  same temporary folder.

### Command-line exporter caches

The command-line exporter keeps its own index in `<output folder>/.index/`: the bundle index (rebuilt whole
when the number of bundles, their total size or the newest modification time changes) and, after the voice step,
`clips.json`, the list of every clip in every sound bank (rebuilt when the bank count or total size changes).
Delete the folder to force a rebuild.

## Network access

limbex works offline. The only network access it ever makes at run time is the optional Spine converter
download:

| What | When | From | Verified by | Stored in |
|---|---|---|---|---|
| SpineSkeletonDataConverter v3.8 (`.exe`) | only after you accept its licence in the app | the author's GitHub release | SHA-256 pinned in the source; a mismatch is discarded | `<data folder>/tools/` |

On Linux the converter isn't downloaded: limbex uses one built from the `tools/SpineSkeletonDataConverter`
submodule of a source checkout, or one you pick. Building limbex from source downloads its build dependencies:
raylib and cJSON at fixed git tags, and the fallback font checked against a SHA-256 (`app/CMakeLists.txt`);
building a package also downloads the Python runtime, wheels and vgmstream, each checked against a SHA-256 in
`packaging/pins.json`. No telemetry, update checks or other requests exist.

## Platforms

| Platform | Game detection | Status |
|---|---|---|
| Windows 10/11 x64, Steam | registry, every Steam library, `X:\SteamLibrary` on each drive | supported, interactive testing in progress for 0.3.0 |
| Linux x86-64, Steam + Proton | `~/.steam`, `~/.local/share/Steam`, Flatpak Steam; download cache inside the Proton prefix | supported (development platform) |
| Game files copied from another machine | choose both folders | supported |
| macOS | not detected; works from source with explicit folders | unverified |

## Environment variables

| Variable | Effect |
|---|---|
| `LIMBEX_APPDIR` | data folder (overrides `portable.txt` and the default) |
| `LIMBEX_UI_SCALE` | interface scale (e.g. `1.5`); default follows the monitor's DPI |
| `LIMBEX_MONITOR` | monitor index to open the window on |
| `LIMBEX_PYTHON` | development: start the backend with this interpreter instead of the bundled one |
| `LIMBEX_DEBUG` | development: enables debug-only backend methods |
| `LIMBEX_DEBUG_AVAILABLE_MB` | development: pretend only this much memory is available (to see the "Waiting for memory" path) |
| `LIMBEX_GAME`, `LIMBEX_CACHE` | test suite: your install, for the game-backed tests |
| `LIMBEX_MEGADOT`, `LIMBEX_SPINE_GODOT`, `LIMBEX_DOTNET_ROOT` | test suite: a local MegaDot + spine-godot runtime for the Spine compatibility tests |
| `TEMP` / `TMPDIR` | temporary folder (see above) |
