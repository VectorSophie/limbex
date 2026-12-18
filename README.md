# limbex

A desktop workbench for browsing and exporting the art, animations and audio of Limbus Company from your own
installed copy of the game. It indexes the game's Unity asset bundles, shows each identity, E.G.O, enemy and
more with its battle animations, and exports exactly what you pick: sprites, Spine skeletons, assembled
animation frames, sprite sheets, particle data and sound.

[Getting started](docs/getting-started.md) ·
[Configuration](docs/configuration.md) ·
[Export formats](docs/export-formats.md) ·
[How it works](docs/architecture.md) ·
[Performance](docs/performance.md) ·
[Status](docs/status.md) ·
[Contributing](CONTRIBUTING.md)

> **Status: v0.3.0 (pre-release).** Identities and E.G.O are the supported release scope: every one is
> browsable, previewable and exportable, and the regression suite runs against a real install. Enemies,
> Abnormalities, NPCs, Story and Audio are available as **experimental** tabs. Verified on Windows 11 and Linux;
> [docs/status.md](docs/status.md) lists exactly what was tested where and what is still open.

limbex contains no game data. Everything it shows or writes comes from the install on your computer, and the
repository and release packages hold only code, documentation and small hand-written metadata. The art, audio and
text belong to Project Moon; use what you export for personal projects and mods, and don't re-upload it.

## What it does

- **Finds the game by itself** (Steam on Windows, Steam/Proton on Linux) or uses folders you point it at.
- **Indexes once, then follows updates.** The first launch reads the bundles' metadata in about a minute; later
  launches take seconds and re-read only bundles that changed.
- **Shows what the game actually plays.** Battle animations are assembled from the game's own Timeline data:
  skills as their coins chain, alternate forms, mutually exclusive branches (an E.G.O's seven bullets, a skill's
  kill ending), additional actors, and independently placed parts like a detached weapon head.
- **Exports what you picked, in the shape you want.** Folders, ZIP or tar.gz; per-sinner or flat layouts; the
  game's original Spine `.json` or converted `.skel`; assembled animation frames as PNG sequences, sprite sheets,
  WebP or GIF; a manifest recording where every file came from.
- **Stays inside a memory budget.** Indexing, previews and exports share one budget, so a 16 GB laptop and a
  workstation both run it without swapping.

What it does not do: it doesn't simulate combat, render Unity particle systems or play Spine animations itself.
Particle and timing data is exported raw so other tools can, and the app says so wherever an animation has
effects it doesn't draw.

## Supported content

| Category | Browse | Preview | Export | Status |
|---|---|---|---|---|
| Identities | 211, by sinner, season, association, trait | card art (Uptie 1/3), battle animations with forms and variants | sprites, portraits, skill icons, effects, SD and illustration Spine, animations, particle data | supported |
| E.G.O | 118, by sinner, season, risk level, Abnormality | card art (awakening/corrosion), skill views, corroded unit | art, skill icons, animations, particle data | supported |
| Enemies | 283 appearances, by association and trait | portraits, animations | sprites, animations, particle data | experimental |
| Abnormalities | 385 appearances, by risk level and sin | portraits, animations | sprites, animations, particle data | experimental |
| NPCs | 191 story-mode prefabs | animations | sprites, animations, particle data | experimental |
| Story | 76 CG and standing-art folders | images | images (standing art as parts) | experimental |
| Audio | 920 FMOD banks, by category | — | every clip as a named WAV | experimental |

Counts are from the game version indexed on 2026-12-19; they follow the game. Experimental tabs work end to end
but haven't been through the same validation as the release scope; see [docs/status.md](docs/status.md).

## Installation

**Windows:** download `limbex-0.3.0-win64.zip` from the release page, unzip it anywhere (paths with Korean or
Japanese characters are fine) and run `limbex.exe`. Nothing else to install: the package carries its own
Python runtime and libraries.

**Linux:** download `limbex-0.3.0-linux64.tar.gz`, unpack and run `./limbex`.

**From source** (any platform with Python 3.11+, CMake and a C compiler): see [CONTRIBUTING.md](CONTRIBUTING.md).

Before the first launch, start Limbus Company once and let it finish downloading: most of the art arrives on
first launch, not with the Steam install.

## Quick start

1. Run limbex. It finds the game and builds its index (a progress bar; about a minute on a recent laptop).
2. Click a sinner's name at the top to filter, or type `/` to search in English, Korean or Japanese.
3. Click a card to inspect it. **ANIMATION** plays its skills; pick a form or variant in the rows above the stage.
4. Select cards (double-click, space, or ctrl+click), choose what to include in the bar at the bottom, and press
   **EXPORT**. Files go to your Desktop under `LimbusExtract` unless you choose another folder in **SETTINGS**.

To save a single animation: open it in the inspector and click **EXPORT THIS** (exactly what's on screen) or
**EXPORT ACTION** (every valid variant of that skill). The frame count is shown before anything is written.

If limbex can't find the game, it says what it looked for and lets you choose the folder; the details are in
[docs/getting-started.md](docs/getting-started.md).

## Usage

| Where | What |
|---|---|
| Top bar | category tabs, filter values (ctrl+click for several), grouping, search |
| Card grid | click inspects; double-click / space / ctrl+click selects; shift for ranges; ctrl+A; esc clears |
| Inspector | ART / SPRITES / ANIMATION; action groups; one row per animation parameter; play, loop, speed, scrub; `i` shows internal names |
| Export bar | contents to include, folder or archive, output folder, **···** for every option and presets |
| SETTINGS | language (English / 한국어 / 日本語), folders, cache, workers and memory, Spine converter, rescan |
| F1 | diagnostics; ctrl+C copies a report for bug reports |

### Command line

The package also contains a command-line exporter for identities that works without the window, on the same
engine: `limbex-cli.cmd` on Windows, `./limbex-cli` on Linux (`limbex` after `pip install`, `python -m limbex`
from a checkout).

```sh
# every identity of two sinners, with voice lines and converted Spine, zipped
limbex-cli ishmael,faust --only art,voice,skel --zip

# everything, no questions, explicit folders (e.g. a copy of the game from another PC)
limbex-cli all -y --game "D:/Games/Limbus Company" --cache "D:/LimbusCache/ProjectMoon_LimbusCompany" --out D:/out

# just the shared UI kit (status, sin and damage-type icons)
limbex-cli --only ui --ui-kit
```

`--help` lists every option. The command line covers identities, their voice lines with story subtitles and the
UI kit; the other categories are in the window for now.

## Export formats

Exports are folders (or one archive) arranged by sinner, by category or flat, with an optional
`limbex-manifest.json` recording, for every file, the bundle and object it came from and whether the identity
owns it or only references it. Animations are written as:

| Format | Output |
|---|---|
| PNG frames | `frame_0000.png …` with one fixed framing per animation |
| Sprite sheet | `sheet.png`, frame rectangles in `animation.json` |
| WebP / GIF | one animated file (WebP lossless) |

Every animation comes with `animation.json`: frame rate, scale, the anchor point's position in the frame, the
chosen form and variant, the timelines it came from, effect windows, audio events and timeline events. Frame rate
(12–60 fps) and scale (50–200 %) are set in the export options. Full reference: [docs/export-formats.md](docs/export-formats.md).

## Configuration

limbex works without configuration. When you need to change something: the game and cache folders, output
folder, language, worker count, memory budget, PNG compression and the Spine converter are in **SETTINGS**;
export choices are remembered and can be saved as presets; `LIMBEX_APPDIR` or a `portable.txt` beside the
executable relocates all of limbex's own data. [docs/configuration.md](docs/configuration.md) documents every
setting, where each cache lives, what invalidates it, and the only network access limbex ever makes (the Spine
converter download, after you agree to its licence).

## How it works

```
limbex (C, raylib)  ──  JSON lines over stdin/stdout  ──  python -m limbex.backend
  window, input, drawing                                    catalog (SQLite), scheduler,
  textures from the cache folder                            index / preview / export workers (UnityPy)
```

A small native frontend draws; a persistent Python backend owns the catalog and does the Unity work in worker
processes under a shared memory budget. Discovery follows the game's own references (prefabs, Timelines,
animation slots, skill data) rather than file names, which is what makes alternate forms, shared sprite sheets
and multi-character skills come out right. The technical write-ups are meant to be useful to anyone building a
similar extractor or Unity asset browser:

- [Architecture](docs/architecture.md): the stack and why, process model, protocol, lifecycle, packaging, testing
- [Asset discovery](docs/asset-discovery.md): bundles, metadata-only indexing, references, ownership, game updates
- [Animation pipeline](docs/animation-pipeline.md): motion slots, Timelines, forms, parameters, the shared sequence engine
- [Spine](docs/spine.md): atlas pairing, layered skeletons, conversion, runtime validation, two case studies
- [Performance](docs/performance.md): measured indexing and export numbers and what changed them

## Performance

On a 4-core / 16 GB Windows laptop the first index of the full game (1,678 bundles) takes about 4 minutes; on a
128-thread workstation it takes about 70 seconds with a 1.6 GB peak. Exporting one sinner's 17 identities takes
20–35 seconds there depending on the memory budget. The numbers, conditions and the commands to reproduce them
are in [docs/performance.md](docs/performance.md).

## Development

```sh
git clone --recursive https://github.com/VectorSophie/limbex && cd limbex
python -m venv .venv && .venv/bin/pip install -e . pytest
.venv/bin/python -m pytest tests                      # unit tests, no game needed
LIMBEX_GAME=... LIMBEX_CACHE=... .venv/bin/python -m pytest -m game tests   # against your install
cmake -S app -B build/app && cmake --build build/app  # the window
```

[CONTRIBUTING.md](CONTRIBUTING.md) covers the layout, the test suites, how to add a curated animation label and
how to add a content category.

## Roadmap

- **0.4** — enemies and bosses: multipart abnormalities, boss phases and transitions, summons, special animations.
- **0.5** — encounter-based browsing (story, Railway, Mirror Dungeon, events), game-mode classifications, NPCs,
  story standing poses, audio clip inspection and subtitles.
- **1.0** — full catalogue validation, stable export formats, cross-platform verification, complete documentation.

## Licensing

limbex's own licence: see [LICENSE](LICENSE). Bundled and optional third-party components and their licences are
listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The Spine converter (PolyForm Noncommercial) and FMOD
are never bundled. Limbus Company and its assets belong to Project Moon; limbex is not affiliated with or endorsed
by Project Moon.
