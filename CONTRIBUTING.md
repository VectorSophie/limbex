# Contributing

Thanks for helping. You don't need to understand the whole codebase to fix something: most contributions touch
one of four places, described below.

**One rule above all: never commit game data.** No sprites, textures, fonts, audio, bundles, Spine files,
screenshots showing game art (the README's own images in `docs/images/` are the maintainer's exception), extracted
output or catalog files, not even as test fixtures. Tests read your own
install at run time. `.gitignore` blocks the common file types as a safety net; the rule is still yours to follow.

## Setting up

```sh
git clone --recursive https://github.com/VectorSophie/limbex && cd limbex
python -m venv .venv
.venv/bin/pip install -e . pytest setuptools    # Windows: .venv\Scripts\pip
cmake -S app -B build/app && cmake --build build/app
```

Run the window against your checkout: `LIMBEX_PYTHON=.venv/bin/python build/app/limbex`. Without
`LIMBEX_PYTHON` the window looks for the bundled runtime of a portable package.

Requirements: Python 3.9+, CMake 3.20+, a C11 compiler (MSVC 2022 with the C++ workload on Windows), git. On Linux,
raylib needs the X11 and OpenGL development packages; on Debian/Ubuntu:

```sh
sudo apt install build-essential cmake libx11-dev libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libgl1-mesa-dev
```

raylib 5.5 and cJSON 1.7.18 are fetched by CMake at configure time (network needed once).

## Tests

```sh
.venv/bin/python -m pytest tests                       # unit tests: no game needed, under a minute
LIMBEX_GAME="<install>" LIMBEX_CACHE="<download cache>" \
  .venv/bin/python -m pytest -m game tests             # against your install, ~10 min
LIMBEX_PYTHON=.venv/bin/python build/app/limbex --selftest   # the window's handshake, crash recovery, shutdown
```

pyproject's `addopts` deselects the `game` tests, so the first command needs no install. The selftest opens a window;
on a headless Linux machine run it under `xvfb-run -a`.

The unit tests currently fail at 74a5cb2 with the newest UnityPy: 1.26 moved `BlockInfo`, which
`limbex/bundlehead.py` imports, and `pyproject.toml` asks only for `UnityPy>=1.20`, so five tests in
`tests/test_catalog.py` fail with an `ImportError`. Until an upper bound is added there, run
`.venv/bin/pip install "UnityPy<1.26"` after the setup above (1.25.4, the version the packages ship; all unit tests
pass with it).

`LIMBEX_GAME` is the folder containing `LimbusCompany_Data`; `LIMBEX_CACHE` the
`…/LocalLow/Unity/ProjectMoon_LimbusCompany` folder. The game-backed tests build a catalog in `~/.cache/limbex-test`
the first time.

The Spine compatibility tests also need a local MegaDot (Slay the Spire 2's Godot fork) and the spine-godot 4.2
extension: set `LIMBEX_MEGADOT` to the MegaDot binary, `LIMBEX_SPINE_GODOT` to the extension's `bin/` folder and, for
the mono build, `LIMBEX_DOTNET_ROOT` to a .NET 8 runtime. Neither is ever committed.

Write the test first and watch it fail. For behaviour that depends on game data, add a game-backed test asserting
structure (counts, references, positions), never a stored copy of an asset.

## Adding a curated label

When an animation parameter shows internal names (`0` / `1`, `UnitID_10316`, `_bulletTimelineInfos[3]`) and you
know what they mean in the game, add a file `limbex/curated/<kind>/<id>.json`:

```json
{
 "entity": "Wild Hunt Heathcliff",
 "params": {
  "form": {
   "label": {"en": "Form", "kr": "형태", "jp": "形態"},
   "scope": "global",
   "source": "game",
   "confidence": "confirmed",
   "evidence": "passive 'Dullahan': mounts Dullahan; prefab 10710_..._RideAppearance",
   "values": {
    "base": {"en": "Without Dullahan", "kr": "...", "jp": "..."},
    "Ride": {"en": "Mounted on Dullahan", "kr": "...", "jp": "..."}
   }
  }
 }
}
```

- Keys under `values` are the internal values the inspector shows with `i`; actions can be labelled under
  `"actions": {"S3": {"label": {...}, "source": ..., "confidence": ...}}`.
- `confidence` is `confirmed` (the game's own text or an unambiguous reference) or `inferred` (deduced; shown as
  "(inferred)"). Say where it came from in `evidence`. Don't guess from asset names alone.
- Labels never add or remove variants. A label for something the engine doesn't find is reported as stale:
  run `pytest tests/test_curated.py` and check the entity in the inspector.
- `<kind>/_default.json` labels apply to every entity of the kind (used for the E.G.O Threadspin pair).

## Fixing an extractor

The extraction rules live in a few modules ([architecture.md](docs/architecture.md#source-layout)):
`identities.py` (what an identity owns), `rigs.py` / `spine.py` (Spine), `timeline.py` / `animset.py` (animation
structure), `preview.py` / `render.py` (placement and frames). Prefer a rule that follows the game's references
over an exception for one entity: if a fix names a specific id, it probably belongs in curated data or the rule is
missing something. Add the failing entity as a game-backed test.

## Adding a content category

A category is a module in `limbex/kinds/` registered in `kinds/__init__.py`. The window needs no changes. The
module provides:

| Name | Purpose |
|---|---|
| `KIND`, `NAME` | id and display name (`{en, kr, jp}`) |
| `STATIC`, `LOC_TABLES` | static-data folders and localization tables to load |
| `FACETS`, `CONTENTS` | filter facets; export content groups `(name, label, default)` |
| `entities(static, loc, cat)` | the browsable list (`Entity(kind, key, names, sort, data)`) |
| `facets(e)`, `contents(e, counts)` | per entity |
| `folder(e, options)`, `plan(db, e, options)` | where it exports, and the work units (`Job`s, one per bundle) |
| `thumb_source(db, e)`, `anim_sources(db, e)` | what previews use (`None` / `[]` if nothing) |
| `PREVIEWS = False` | optional: no art/animation views |

`kinds/enemy.py` (with `_unit.py`) is a compact example; `kinds/audio.py` one without previews. Anchor entities on
something the game data names, keep unlabelled finds browsable under internal names, and add a game-backed test
for coverage and one export.

## Platform issues

Windows-specific code is in `app/src/*_win.c`, `limbex/backend/lifetime.py` and `packaging/windows/build.ps1`,
which builds and tests the portable ZIP on a Windows machine. Please include the F1 diagnostics report with
platform bugs.

## Checks

The `build` workflow (`.github/workflows/build.yml`) runs on every push and pull request, with two jobs that must
pass:

- `linux` (Ubuntu 24.04, Python 3.12): unit tests; a non-editable wheel install checked with `packaging/smoke.py`,
  `limbex --help` and the curated labels; the CMake build; `packaging/build.py --target linux64`; the unpacked
  package's `--selftest` and `smoke.py` from a Korean path in a clean environment.
- `windows` (Windows Server 2025, Python 3.12): `packaging/windows/build.ps1`, which tests, builds, packages and
  smoke-tests the portable ZIP.

Both jobs install the newest UnityPy for their unit-test step, so until the upper bound is added that step hits
the UnityPy 1.26 `ImportError` described above.
There is no formatter or linter configuration. Before opening a pull request, run locally at least the unit tests,
the CMake build and the selftest from [Tests](#tests); if you touched the extractors or a category, also the
game-backed tests.

## Pull requests

Work on a branch and open a pull request against `main`, describing what changed and how you tested it. The
maintainer reviews pull requests and merges them; there is no other reviewer.

- Keep changes focused; describe what you checked (which tests, which entities in the window).
- Commit messages: a short summary line in the imperative or as `area: what changed`, then why.
- New dependencies need a reason, a licence compatible with redistribution in the packages, and an entry in
  `THIRD_PARTY_NOTICES.md` and `packaging/pins.json`.
- Commits made with a coding agent end with an `Assisted-by: <tool>` trailer; do not add `Co-authored-by` lines for
  tools.

Contributions are accepted under the repository's licence, MIT (`LICENSE`).
