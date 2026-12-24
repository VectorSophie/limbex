<h1 align="center">limbex</h1>

<p align="center">
  A native workbench for browsing and exporting Limbus Company's art, battle animations, Spine skeletons and
  audio from your own install. It indexes the game's Unity bundles without decompressing them, follows the game's
  own references to find what belongs to what, and assembles animations from the game's Timeline data.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey" alt="Windows, Linux">
  <img src="https://img.shields.io/badge/version-0.5.2-8b0000" alt="version 0.5.2">
</p>

<p align="center">
  <a href="#getting-started">Getting started</a> ·
  <a href="#technology">Technology</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#performance">Performance</a> ·
  <a href="#on-your-computer">On your computer</a> ·
  <a href="docs/status.md">Status</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

![limbex: the identity grid grouped by sinner, and the inspector playing The Index Nursefather Yi Sang's scythe skill, with its weapon actions and form selector](docs/images/limbex.png)

> **Status: 0.5.2, early beta.** Nine categories index, preview and export: identities, E.G.O, enemies, encounters,
> NPCs, story, backgrounds, interface resources and audio, checked by 270 unit tests and a 100-test suite run
> against a real install. Game updates rebuild only the categories they touch. Linux is the development platform;
> Windows 11 runs the build, tests and package smoke tests on every release, and the window was measured there on a
> 16 GB laptop in use. [docs/status.md](docs/status.md) says exactly what was verified where.

## What this is

limbex reads the game files already on your computer and lets you browse everything as the game shows it: every
identity and E.G.O with its card art and battle animations, forms and variants, and export exactly what you pick,
in the shape another tool needs (sprites, Spine skeletons paired with the right atlas, assembled animation frames,
sprite sheets, raw particle data, sound).

It started as a script to get Spine skeletons out for Slay the Spire 2 mods, and grew into a general workbench
when it turned out that getting the *right* files out of a Unity game is mostly a problem of following references,
not of reading files.

It is not a game modding framework, a Unity renderer or a combat simulator. It doesn't render particle systems or
play Spine animations; it exports their data for tools that do, and says where something isn't drawn. It contains
no game data: the release packages hold only code and small hand-written metadata, and the repository adds
documentation and the screenshots above. The game's content belongs to Project Moon; use what you export for
personal projects and mods,
and don't re-upload it.

| Category | Browse | Preview | Export | Status |
|---|---|---|---|---|
| Identities | 211, by sinner, season, association, trait | card art (Uptie 1/3), battle animations with forms and variants | sprites, portraits, icons, effects, SD and illustration Spine, animations, particle data | supported |
| E.G.O | 118, by sinner, season, risk, Abnormality | card art (awakening/corrosion), skill views, corroded unit | art, icons, animations, particle data | supported |
| Enemies | 576 entries (bosses with their phases, forms and companions; 96 Shadows referencing their identity), by where they appear, class, function, role per encounter, community tier, encounter format, association | portraits, animations with phase / form, part state and part isolation | sprites, animations, particle data, part maps, complete bosses with relationship manifests | supported in 0.4 (572 entries animate; Spine enemies export their skeletons, not previewed) |
| Encounters | 7,230 stages by mode and where (Canto, theme pack, line, raid, floor) | waves, units (linked to Enemies), battle map | battle map, stage data (JSON), complete stages (maps and enemies once) | supported in 0.5 |
| NPCs | 191 prefabs (155 named in EN/KR/JP) and 45 RPG swarm mobs | animations; swarm mobs on their data timing | sprites, animations | supported in 0.5 |
| Story | CG folders, standing art, story characters with expressions, 10 story Spine scenes | expressions assembled from the layers | images, assembled poses and parts, Spine | supported in 0.5 |
| Backgrounds | 335 battle maps, the story backgrounds | the game's flattened map composite | composite, map layers | supported in 0.5 |
| Resources | 9,613 UI sprites by category (status effects, skill icons, E.G.O gifts, banners, announcers, art) | named from localization | images | supported in 0.5 |
| Audio | 920 sound banks | playable clips with EN/KR/JP subtitles (story lines with speakers); identity and announcer lines too | named WAVs | supported in 0.5 |

Every category also has an **Event** facet: the release a piece of content came with (61 Cantos, events, Walpurgis
Nights, Mirror Dungeon seasons and Railway lines), read from the game's own file names. Story includes every story
whose dialogue survives, collaborations included.

## Getting started

Download the latest release from the [Releases page](https://github.com/VectorSophie/limbex/releases):
`limbex-<version>-win64.zip` (Windows 10/11) or `limbex-<version>-linux64.tar.gz` (glibc 2.28+), with SHA-256
checksums. They are self-contained: unzip anywhere (Korean and Japanese paths work) and run `limbex.exe` or
`./limbex`. To build from source instead, see [CONTRIBUTING.md](CONTRIBUTING.md#setting-up).

1. Start Limbus Company once and let its in-game download finish; most art arrives then, not with Steam.
2. Run limbex. It finds the game, builds its index (a progress bar), and shows the cards.
3. Click a card. **ANIMATION** plays its skills; the rows above the stage pick a form, weapon, bullet or ending.
4. Select cards (double-click, space, ctrl+click), tick what to include, press **EXPORT**. For one animation:
   **EXPORT THIS** or **EXPORT ACTION**, with the frame count shown first.

[docs/getting-started.md](docs/getting-started.md) is the full walkthrough; [docs/export-formats.md](docs/export-formats.md)
describes every output. There is also a command-line exporter for identities:

```sh
limbex-cli ishmael,faust --only art,voice,skel --zip          # two sinners, voice lines, converted Spine, zipped
limbex-cli all -y --game "D:/Limbus Company" --cache "D:/cache/ProjectMoon_LimbusCompany" --out D:/out
```

![Magic Bullet's corrosion skill in the inspector: one row picks the bullet (1–7), another the inferred Threadspin background, with frame counts for exporting this variant or every one](docs/images/animation-variants.png)

![The export options panel over the inspector: archive type, folder layout, PNG compression, animation frame rate, scale and format, Spine format and version](docs/images/export-options.png)

## For beta testers

New here? [docs/beta-guide.md](docs/beta-guide.md) is the short version: what limbex does, how it works in plain
words, what to expect, and the known rough edges.

- **Windows SmartScreen** says "Windows protected your PC" because the app isn't code-signed yet: **More info → Run
  anyway**.
- **Reporting a bug:** open an issue ([Bug report](../../issues/new?template=bug.md)) or send it to the maintainer,
  with what you clicked, what happened, and `backend.log` from limbex's data folder (`%LOCALAPPDATA%\limbex` on
  Windows, `~/.cache/limbex` on Linux). If you exported something, the export's `limbex-manifest.json` helps too.
- limbex never sends anything anywhere, so a report only contains what you attach.

## Technology

| Role | Technology | Version | Kind |
|---|---|---|---|
| Window | C11 + [raylib](https://www.raylib.com/) | raylib 5.5 | pinned build dependency (git tag) |
| Frontend ↔ backend messages | JSON Lines, [cJSON](https://github.com/DaveGamble/cJSON) in C | cJSON 1.7.18 | pinned build dependency (git tag) |
| Extraction engine | CPython | 3.12.10 (Windows), 3.12.16 (Linux) bundled; **3.9+** from source | bundled runtime |
| Unity deserialization | [UnityPy](https://github.com/K0lb3/UnityPy) | 1.25.4 | bundled (pinned wheel) |
| Images | [Pillow](https://python-pillow.org/) | 13.0.0 | bundled (pinned wheel) |
| Catalogue | SQLite (Python's `sqlite3`) | 3.49.1 (Windows), 3.55.0 (Linux) runtimes | bundled with Python |
| Audio decoding | [vgmstream](https://github.com/vgmstream/vgmstream) | r2168 | bundled |
| Spine 4.0 JSON → 4.2.11 `.skel` | [SpineSkeletonDataConverter](https://github.com/wang606/SpineSkeletonDataConverter) | release v3.8 | optional, downloaded with consent (PolyForm Noncommercial) |
| Build | CMake | 3.20+ | build requirement |
| Spine runtime validation | MegaDot (Slay the Spire 2's Godot 4.5.1 fork) + spine-godot | 4.5.1-m.16, spine-godot 4.2 | test environment, not shipped |

Why these:

- **raylib** draws the interface the way the game does (nine-sliced panels, the game's own fonts and sprites read
  from your install) without fighting a widget toolkit, and makes one small native executable. Three prototypes
  (egui, Slint, raylib) were built first; raylib won on look and size (1.5 MB vs 13–45 MB).
- **UnityPy** reads Unity's serialized type trees, compressed bundles and texture formats, and exposes every field
  of the game's own components by name, which is what reference-following needs.
- **A separate Python backend** keeps the window responsive and survives a bad bundle; **worker processes** do the
  decoding in parallel (threads don't help: UnityPy holds the GIL) and give memory back when they exit.
- **SQLite** stores ~840,000 indexed objects in one file with per-bundle transactions, so an interrupted index
  resumes instead of restarting.
- **JSON Lines over stdin/stdout** is the simplest IPC that behaves identically on Windows and Linux and dies with
  its parent.
- **External converters stay external** when their licences require it: the Spine converter is never bundled.

The full inventory with licences is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); the reasoning in
[docs/architecture.md](docs/architecture.md).

## Architecture

```mermaid
flowchart LR
    subgraph clients [entry points]
        GUI["limbex window<br/>C11 + raylib"]
        CLI["limbex-cli<br/>command-line exporter"]
    end
    GUI <-- "JSON Lines over stdin/stdout<br/>requests, replies, job events" --> BE
    subgraph backend [python -m limbex.backend]
        BE["protocol server<br/>config, jobs"] --> SCH["scheduler<br/>shared memory budget"]
        BE --> CAT[("catalog.sqlite<br/>bundles, objects, entities")]
    end
    SCH --> IW["index workers"]
    SCH --> EW["export workers"]
    BE --> PW["preview workers (2, kept warm)"]
    CLI --> ENG
    IW & EW & PW --> ENG["shared engine (limbex/)<br/>UnityPy, discovery, animation, Spine, render"]
    ENG -- read only --> UB[["game install + download cache<br/>Unity bundles, sound banks"]]
    PW --> PC[("previews/, skin/<br/>in limbex's data folder")]
    PC -. "images read by path" .-> GUI
    EW --> OUT[["export folder / archive"]]
    EW -. "optional" .-> CONV["Spine converter<br/>(external, consented)"]
    EW -. "audio" .-> VGM["vgmstream"]
```

The window never touches Unity data; it draws what the backend sends and loads preview images from limbex's data
folder. The command-line exporter doesn't talk to the backend: it calls the same engine directly in its own
processes. Every pool of worker processes starts through one initializer that makes the worker exit when its
parent does, so nothing survives a crash or a closed window.

## How it works

The interesting part of an asset extractor isn't reading a texture; it's knowing which textures, clips and
skeletons belong together, which of them the game actually shows, and when. These notes are written for anyone
building something similar for another Unity game. Each links to the full write-up.

```mermaid
flowchart LR
    A[[Unity AssetBundles]] --> B["metadata-only scan<br/>object tables, containers, references"]
    B --> C["reference resolution<br/>PPtr file_id → CAB → bundle"]
    C --> D["entity discovery<br/>static data + localization"]
    D --> E["appearance prefabs<br/>renderers, animators, motion table"]
    E --> F["Timeline interpretation<br/>tracks, clips, bindings, groups, markers"]
    F --> G["AnimationSet<br/>forms · actions · parameters · layers"]
    G --> H["shared sequence engine<br/>sampled frames + placed layers"]
    H --> I["inspector preview"]
    H --> J["assembled export<br/>PNG · sheet · WebP · GIF"]
```

### Asset discovery

**Indexing doesn't need the pixels.** A Unity bundle is a header, a block table and compressed blocks holding
*serialized files* (object tables, type trees, container paths) and *resource files* (raw texture and audio bytes).
An index only needs the first kind. limbex parses the header and block table itself and decompresses only the
serialized-file blocks; the largest bundle went from 4.7 GB of memory to 0.3 GB to index, and anything the fast
path doesn't recognize falls back to the full loader. A full run produced a catalog identical to the full loader's,
row for row.

**References, not file names.** Objects point at each other with `(file_id, path_id)` pairs: `file_id 0` is the
same serialized file, any other value indexes its list of external CABs, which the index maps to bundles. Starting
from what the game starts from (static data → appearance prefab → its components → clips → sprites → textures)
and following those pointers finds exactly what a character can draw. Name matching fails in practice: the game
spells names several ways, several characters share a bundle, skills draw other characters, and every E.G.O view
has clips called `Recorded`.

**Ownership is explicit.** Each exported file is recorded as *owned* (drawn by the entity's own renderers),
*referenced* (drawn, but owned elsewhere: a shared effect sheet, a partner in a skill) or *derived* (made by
limbex), with the bundle and object it came from, in a manifest. Content no static data names (a new enemy after a
game update) stays browsable under its internal name rather than disappearing.
→ [docs/asset-discovery.md](docs/asset-discovery.md)

### Animation processing

Battle animation is **sprite-based**: a hierarchy of `SpriteRenderer`s whose `AnimationClip`s swap poses and move
parts. Spine is used for cut-ins and illustrations. A character's prefab has a **motion table** (`motionList`:
slot → the `TimelineAsset` per coin), and skill data names each skill's slot, so actions get their in-game names.

The hard part is **branches**. Timelines hold alternatives the game picks in code (two forms, nine weapons, a
knockback ending) next to folders that simply play together, and nothing says which is which. limbex decides from
evidence: groups that drive the **same renderer** can't both play; **name families** (`0/1`, `promotion_Before/After`,
`Normal/Upgrade`) are alternatives; organizational folders are layers; unrecognized siblings are exposed under
their internal names and marked *unconfirmed*; groups in different coins are sequential. Muted tracks are recorded,
not dropped (one form is authored entirely muted and unmuted in code).

The result is a generic **AnimationSet**: forms (separate prefabs), actions (motion slots, plus `Follow` actions
when a character joins another's skill), parameters with their values and the evidence for them, and only
variants that exist in the data. **Layers** (a weapon, a detached part, an effect renderer on another track) are
placed by composing transform hierarchies with each clip's position, scale, rotation and enable curves, and sorted
by their renderers' sorting order. The **same sequence data and compositor** drive the inspector and the export; a
test compares an exported frame with the inspector's rendering pixel for pixel. Particle systems, movement markers
and cameras aren't simulated: their raw data is exported with the timing of every variant.
→ [docs/animation-pipeline.md](docs/animation-pipeline.md)

### Spine compatibility

A skeleton names attachments; an atlas maps them to regions on texture pages; runtimes pair skeleton and atlas
**by file name**. The game pairs them by reference (`SkeletonDataAsset` → `AtlasAsset`), often under different
names, so every skeleton is renamed after its game-referenced atlas, and every exported folder is checked the way a
runtime resolves attachments: each region, mesh and linked mesh in every skin must exist in the atlas, and every
page beside it.

*Case: Hanafuda.* A mod author got `Error reading attachment: back_hair` in Slay the Spire 2. Reproduced exactly
in headless MegaDot with spine-godot: the illustration skeleton had been paired with the SD idle atlas, two files
with nearly the same name from two rigs. The general fix: SD and illustration rigs go to separate folders, pairing
follows game references, every folder is validated, and the reproduction is a regression test.

*Case: Ahab's back hair.* The game draws some characters from several Spine skeletons stacked in the prefab; a
runtime that loads one skeleton per character lost the back hair. limbex combines same-space layers into one
skeleton (shared bones, renamed collisions, remapped weighted-mesh bone indices, merged draw order, an explicit
placement bone for offset layers, disabled layers kept separate) and checks the result renders identically to the
layered original in the official spine-cpp 4.0 and 4.2 runtimes.

Conversion to Spine 4.2.11 `.skel` uses the external converter (release v3.8; the version of the tool, not of the
format), with inputs normalized for known runtime differences. The whole exported roster loads in MegaDot 4.5.1 +
spine-godot 4.2, which is what Slay the Spire 2 runs.
→ [docs/spine.md](docs/spine.md)

### Performance engineering

- **Processes, not threads**, spawned identically on every platform; workers run `gc.collect()` and `malloc_trim`
  after every unit, because UnityPy's reference cycles otherwise held 2.5 GB per worker.
- **One memory budget** for everything running: each unit reserves an estimate (`95 + 29 × bundle MB + 12 ×
  direct-dependency MB`, 1.0–1.4× the measured peak for heavy units) before it starts; previews, backend and window
  hold fixed reservations in the same ledger. A unit larger than the whole budget runs alone, only if the machine's
  free memory covers it.
- **Incremental everything:** bundles re-read only when their size or time changes, per-bundle transactions,
  previews rebuilt only when a source bundle changed.
- **Exports** are cut into one unit per bundle, so a shared bundle is decoded once; PNGs default to zlib level 1
  (about 3× faster than level 6 for 19 % larger files, still lossless).
- **Interactive work never waits for bulk work** (0.5): a warm launch shows the existing catalog and checks for
  game updates afterwards, rebuilding entities only when their inputs changed, in a child process committed at once;
  the backend never parses a bundle itself (UnityPy holds Python's interpreter lock while it does); a priority queue
  serves the selected entry before thumbnails; the window thread only uploads textures, decoded on a thread.
  [docs/architecture.md](docs/architecture.md#interactive-work-who-waits-for-what) has the diagram and the cache
  layers.
→ [docs/performance.md](docs/performance.md)

## Performance

Measured on two machines; the workstation shows scaling, the laptop is the realistic case.

| | Workstation | Laptop |
|---|---|---|
| Hardware | AMD EPYC 9554 (64 cores / 128 threads), 251 GB, NVMe, Linux | Intel i5-1135G7 (4 cores / 8 threads), 16 GB, SSD, Windows 11 |
| Cold index (1,678 bundles, 18 GB) | **73 s**, peak 1.5 GB, ≤ 8 cores busy | 232 s (0.2 package, 2026-12-18) |
| Warm start: first catalog query answered / update check | 0.35 s window usable / 0.08 s (0.5) | 0.53–0.81 s / 3.4 s in the background (0.5; was 2.5 s and a 99 s rebuild) |
| Selecting an entry (details) / going back to a tab | 0.6 ms / one frame | 2.6 ms / one frame |
| First launch: first category usable / all done | 52 s / about 85 s (0.5.1) | 158 s / 300 s (0.5.1; before, nothing until the end) |
| Game update touching one category | 2–14 s instead of a full rebuild (36 s) (0.5.1) | — |
| Window while in use (0.5.1): frames median / p95, search | 16.7 / 16.7 ms, 86 ms during an export | 16.7 / 17–50 ms, 0.2–0.3 s (6–7 GB free) |
| One sinner (17 identities, 2,706 files, 484 MB) | 22–32 s at a 16 / 8 GB budget, peak 6–11 GB | not yet re-measured |
| One skill, every variant (135 frames) | 5.6 s | not yet re-measured |
| Data folder after indexing | catalog 294 MB, interface art 8 MB; previews grow with use | similar |
| Portable package | Linux: 83 MB `.tar.gz`, 278 MB unpacked | Windows: 30 MB `.zip`, 74 MB unpacked |

Workstation figures are from 2026-12-19 with `tools/bench.py`; peak memory is the proportional set size of the
whole process tree.

**Indexing memory: 43 GB → about 1.5 GB.** The first indexer opened every bundle with a general-purpose loader at
127 processes and peaked at 43,078 MB. The 0.3.0 indexer reads only bundle metadata, runs at most 8 processes and
also builds every category's entities; it peaked at 1,514 MB on the same machine and install (1,678 bundles both
times), about a
96 % reduction. This compares two implementations with different concurrency and slightly different work, not one
variable; the [performance notes](docs/performance.md) break down which change contributed what (the scanner
alone: 1.9 GB at 8 processes, 1.3 GB at 4).

The memory budget held in every export run above. A unit larger than the whole budget can still exceed it: limbex
runs such a unit alone, and only when the machine's free memory covers it. On the 16 GB laptop (idle, 0.3.0
package) a cold index took 200 s and exporting one sinner 86 s, peaking at a 3.7 GB working set; an earlier
attempt with under 1 GB available exposed a budget accounting bug, and limbex now waits and says so when memory
is short, rather than crawling.
Methodology and commands: [docs/performance.md](docs/performance.md).

## On your computer

```
game install (read only)                  limbex's data folder (%LOCALAPPDATA%\limbex, ~/.cache/limbex)
  LimbusCompany_Data/  localization,        catalog.sqlite   index of every bundle + entities     created on first launch
                       sound banks          previews/        thumbnails, animation data           created as you browse
game's download cache (read only)            skin/            the game's interface art, copied     first launch
  LocalLow/Unity/ProjectMoon_LimbusCompany/   tools/           Spine converter, if downloaded       on consent
    <hash>/<hash>/__data  (bundles)           config.json, presets/, backend.log
                                          output folder (Desktop/LimbusExtract)
                                            exports; .limbex-partial-<job> while one runs
```

- **First launch** finds the install and the game's download cache (Steam libraries on Windows, Steam/Proton on
  Linux, or folders you choose), indexes the bundles, then builds the categories one by one, the one you open
  first, and copies a few of the game's interface sprites and fonts for the window's look.
- **Game updates:** later launches re-read only bundles whose size or modification time changed, rebuild only the
  categories whose inputs changed, and keep every preview whose source bundles didn't change.
- limbex's data folder is its own cache, separate from the game's download cache, which is only ever read.
  SETTINGS shows sizes, clears previews, moves the folder, and changes the game folders. Deleting the folder
  resets limbex.
- **Relocating:** `LIMBEX_APPDIR=<dir>`, or an empty `portable.txt` next to the executable to keep everything in a
  `data` folder beside it.
- **Offline:** limbex makes no network requests, except downloading the optional Spine converter after you accept
  its licence (SHA-256 checked).

The full reference, including every setting, default, size and invalidation rule:
[docs/configuration.md](docs/configuration.md).

## Documentation

| | |
|---|---|
| [Getting started](docs/getting-started.md) | install, first launch, browsing, the inspector, exporting |
| [Configuration](docs/configuration.md) | settings, data folders, caches, network, platforms, environment variables |
| [Export formats](docs/export-formats.md) | folder layouts, animation and particle outputs, the manifest |
| [Architecture](docs/architecture.md) | stack, processes, scheduler, lifetime, packaging, testing |
| [Asset discovery](docs/asset-discovery.md) · [Animation pipeline](docs/animation-pipeline.md) · [Spine](docs/spine.md) | implementation write-ups |
| [Performance](docs/performance.md) | measurements, conditions, reproduction |
| [Game data notes](docs/game-data-notes.md) | where the game's files mislead: battle formats posing as classes, colliding stage ids, missing Canto X stages, placeholder names, misspellings |
| [Enemies](docs/enemies.md) | how limbex models enemies: axes and their sources, encounter rows, community claims, phases and forms |
| [Event report](docs/event-report.md) · [Enemy roles](docs/enemy-roles-report.md) | generated reports: what each release left in the install; enemy roles per encounter |
| [Status](docs/status.md) · [Troubleshooting](docs/troubleshooting.md) · [Protocol](docs/protocol.md) | what's verified, fixes, backend protocol |

## Development

```sh
git clone --recursive https://github.com/VectorSophie/limbex && cd limbex
python -m venv .venv && .venv/bin/pip install -e . pytest setuptools
.venv/bin/python -m pytest tests                       # unit tests, no game needed
cmake -S app -B build/app && cmake --build build/app   # the window
python tools/demo_data.py demo && LIMBEX_APPDIR=demo LIMBEX_PYTHON=.venv/bin/python build/app/limbex   # try it without the game
```

[CONTRIBUTING.md](CONTRIBUTING.md) covers the game-backed tests, adding a curated label and adding a content
category.

## Roadmap

- **0.3** — identities and E.G.O, supported; other categories experimental.
- **0.4** — enemies, bosses and abnormalities: multipart rigs, phases and transitions, special animations.
- **0.5** — encounter-based browsing (story, Intervallos, Reflectrial, Railway, Mirror Dungeon, other modes),
  localized NPCs, assembled story characters, backgrounds and interface resources, audio playback with subtitles,
  and an interactive-first architecture (warm launch in under a second, details in milliseconds).
- **0.5.1** — incremental game updates, progressive first launch, memory-aware previews and exports, story
  dialogue, cutscenes and the Event facet.
- **0.5.2** — exports for animators and modders: animations as sprite sheets with Aseprite JSON, Godot
  SpriteFrames, and battle animations as a Spine rig for Slay the Spire 2. *(current)*
- **1.0** — full catalogue audit, stable formats, cross-platform verification.

## Licence

limbex's own code is MIT-licensed ([LICENSE](LICENSE)). That covers limbex only: not the bundled third-party
components ([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)), not separately licensed tools such as the Spine
converter, and not any game content. Limbus Company and its assets belong to Project Moon; limbex is not affiliated
with or endorsed by Project Moon.
