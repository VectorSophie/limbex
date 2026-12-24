# Changelog

## 0.5.2 — in development

Beta feedback: exports for animators and modders.

- **Animations on by default,** one sprite sheet per action (pages of at most 8192 px); frame-by-frame PNGs only when
  chosen. Idle, move, guard, evade, damaged and dead are exported too (they were skipped).
- **Sheets come with Aseprite-style JSON** (read by Godot, Phaser and Unity importers) and, per character, a Godot 4
  `SpriteFrames` + `AnimatedSprite2D` scene with every action on one pivot.
- **Battle animation as a Spine rig** (Identities, "Battle animation (Spine)"): one Spine 4.2 skeleton with every
  action, its atlas, the converted `.skel`, and an `images/` folder for Spine's Import Data. Loads in spine-godot on
  Slay the Spire 2's Godot.
- Raw Unity clips and timelines moved to a "Raw game data" group, off by default.
- Hanafuda Ishmael's frames are no longer filed as Meursault's (`poses/Meursault/`): her skill clips are named
  after him but draw her.

## 0.5.1 — 2026-12-24

- **Story dialogue from the text itself:** every story with surviving dialogue is a Story entry (999), placed by the
  story theater, identity stories, a stage's story reference or its id family (inferred, marked), else unplaced;
  retired events included (the Arknights collaboration's 19 stories). The inspector says whether a voice and the
  speakers' standing art survive; export writes text and JSON per language and subtitles for voiced stories.
- **Cutscenes:** the 123 in-battle cutscene prefabs as Story entries; units whose battle prefab is gone but whose
  appearance survives inside one (the Last Knight; the distorted Mayors, stored as "Meyers", matched by id) are named
  on it and linked from their stages as cutscene art, not as a combat rig.
- **Event facet** across Enemies, E.G.O, Identities, Story, Audio, Backgrounds, Resources and Encounters, from the
  release codes in the game's static-data file names, named by their stages' chapters (61 releases). It groups; it
  never calls an event retired. `tools/event_report.py` lists per release what survives and what is missing or
  dangling (`docs/event-report.md`), with an older Addressables catalog as optional supplementary evidence.
- A damaged catalog is set aside and rebuilt instead of hanging the window.
- **Incremental updates:** a game update rebuilds only the categories whose inputs changed (recorded asset queries,
  static-table content, localization, install files, the categories they read), publishing in one transaction;
  unaffected previews, tabs and selections stay. A changed art bundle: 2 s instead of a 36 s rebuild.
- **Progressive first launch:** after the shared bundle index, categories open one by one; the one you open is built
  next; tabs say building, waiting for another category, or queued.
- **Previews:** identical requests share one build; a bounded prefetch ahead of the scroll; thumbnails scrolled away
  are dropped before they start.
- **Exports run in a child process** at lower priority; the window stays at 16.7 ms frames during a full export; a
  cancel stops at once and leaves nothing behind.
- Found on the laptop and fixed before release: exports in the child failed on Windows (its progress file was
  replaced while being read); the child kept its starting memory budget instead of following what's available (a
  machine in use fell to 1.1 GB free); setting a damaged catalog aside failed on Windows (the file was still open).
- **Memory on a machine in use** (found on a 16 GB laptop with 5–7 GB free): the entity rebuild peaks at 1.7 GB
  instead of 4.3 GB (tables released as soon as no category needs them) and 20 s instead of 35 s; preview workers
  run at lower priority, are recycled when large and idle, and a thumbnail that doesn't fit in available memory
  (with 1.5 GB headroom, and the rebuild's share reserved while it runs) is deferred and retried instead of run; a
  clicked preview always runs. Export units measure what they really use and later units are admitted on the
  corrected estimate.
- **Catalog reads run side by side** (one read connection per thread): a slow lookup no longer holds up searches
  and tab switches (laptop search 6–20 s → 0.2–0.6 s).
- Character thumbnails come from the default sprites or the idle animation's first frame instead of a full
  dependency walk (an NPC thumbnail took up to 4 GB).

## 0.5.0 — 2026-12-21

### Responsiveness

See docs/performance.md#interactive-latency-05x for the measurements.

- A warm launch shows the catalog at once and rebuilds entities only when the game or limbex changed (in a child
  process; the window keeps the previous catalog until the new one is committed).
- Selecting an entry answers in tens of milliseconds whatever else runs: bundles are only ever parsed in preview
  workers, the selected entry's preview goes before queued thumbnails, a preview for an entry already left is
  dropped.
- Lean catalog queries, SQL facet counts, out-of-order replies ignored; textures decoded off the window thread with a
  bounded GPU cache; tabs keep their filters, search, scroll and selection.
- Fixed: the lines view retried an error every frame and could ask with another tab's kind; the texture cache stopped
  loading after about 12,000 images; a failed preview showed "loading" forever.
- Encounters: events without unlock text are named by their chapter title (the Arknights collaboration reads
  "Pilgrimage of Compassion"). Game data notes record how the game keeps retired events.
- Windows: the backend polls stdin every 2 ms while the window is talking (a fixed 20 ms added to every request).
- Story thumbnails look their sprites up by an indexed folder prefix (a scan of every asset row: 4 s each on the
  laptop); the GLOB index covers any container prefix.
- The preview folder is bounded (2 GB by default, `preview_cache_mb`): least recently used entries go first.
- Encounters: "Enemies (complete)" exports every unit's Enemies entry with the stage; maps and units shared by several
  selected stages are written once, in their own category's folder (`encounter.json` lists them).
- Fixed (0.5.0rc1): switching tabs crashed the window. The switch swapped the cards while the grid was still drawing
  that frame; switches now apply at the start of the next frame. The scripted bench clicks tabs the same way.
- A full rebuild drops categories an older limbex had (0.4's abnormality rows lingered).
- Tools: `LIMBEX_BENCH` (scripted window run), `LIMBEX_TRACE` (per-request timing), `tools/bench_ui.py`. The game
  suite runs in 11 minutes instead of 43.

### Content

- Audio: story-voice banks (`1D101A`…) and the Canto 10 RPG bank are categorised (they were under Other).
- NPCs: real EN/KR/JP names for 155 of 191, joined through the RPG system's prefab keys (the folder number isn't
  the key); dev placeholders fall back to the folder name; other NPCs sharing a prefab are searchable aliases.
- Story characters: one entry per standing art the story's model codes use, named in EN/KR/JP (codes searchable);
  an Expression picker shows each `face_*` assembled on the body from the layers' own positions and sort order; export
  writes every assembled pose and the parts.
- Backgrounds tab: 335 battle maps (previewed by the game's own flattened composite, with the stages and modes that
  use each; export the composite and the map's layer sprites) and the story backgrounds by episode.
- Resources tab: 8,284 UI sprites by category, named from localization: status effects (1,698 of 1,767), skill icons,
  E.G.O gifts, panic types, profile banners and tickets, extraction banners, announcers; loading, chapter and stage art.
- Lines: a LINES view plays sound clips with their subtitles in EN/KR/JP: an Audio bank's clips (a story bank's in
  scene order with speakers), an identity's voice lines with their labels, an announcer's lines. Decoded on demand.
- Encounters tab: 7,230 stages by mode and where (Canto, theme pack, line, raid, floor), named by stage node or units;
  waves with map and units (count, level, place), each unit opening its Enemies entry; previewed by the battle map;
  export the map and the stage data as JSON.
- Extras: all 45 RPG swarm mobs animate on their data timing (frame count and fps per state over their sheet slices);
  10 story Spine scenes export through the shared Spine pipeline; Resources adds Mirror Dungeon event art, Sephirah,
  Schemacraft, credits and tutorial screens.

## 0.4.0 — 2026-12-20

Enemies, bosses and Abnormalities join identities and E.G.O as the supported scope. 0.4.0rc1 was published
the same day as a release candidate.

Since rc1:

- Spine enemies (the Red Buddha, Jeanne's third phase) export their skeletons through the identity Spine pipeline
  (paired, filed, rig files, `.skel`, `spine.check`), and the converted skeletons load in MegaDot.
- Assembled animation exports always carry the part map (`parts.json`); a test holds it.
- `docs/animation-pipeline.md` explains the three motion representations and lists every unsupported case.
- Enemy actions carry the names of the skills that play them (S5 "Charge In"); skill slots no unit plays say so;
  skills performed in the idle pose don't rename it.
- Prefabs a unit names exactly are catalogued whatever their suffix (Choi's second phase, the Queen of Hatred).
- Card captions show "+N" when an enemy appears in more modes than the first.
- Peculiar data details documented (`docs/game-data-notes.md`).

In rc1:

- One Enemies catalogue replaces the Enemies and Abnormalities tabs: every appearance from the regular, focused
  and support unit tables, browsed by where it appears (story, Mirror Dungeon, Railway, Reflectrial, Schemacraft,
  Luxcavation; overlapping), class (Abnormality / Distortion, Effloresced E.G.O, Peccatulum, human, support,
  mechanism), encounter format, association, risk and sin.
- Enemy data model: mode, class, function, role, community tier and encounter format are separate facets, each
  marked game or curated. Roles come from the game's stage data per encounter (`limbex/encounters.py`): story boss
  stages, Intervallo dungeon nodes, Mirror Dungeon pools and named bosses, Railway boss nodes, Reflectrial main units,
  Schemacraft elite / boss / final-boss sets. Walpurgis Night and events are their own modes.
- Community tiers (mid-boss, final boss...) from a namu.wiki survey, one claim per row with its encounter and source,
  never collapsed; ambiguous name matches are narrowed by mode or reported (`docs/enemy-roles-report.md`).
- Shadows / Peccatula Invidiae: 96 enemy entries that reference their identity's assets instead of copying them.
- Bosses: phase prefabs (from the game's phaseIDList, or a phase suffix) merge into one entry with a phase / form
  picker; transformations, mode copies and versions are their own entries, linked both ways; companion units
  (actors, summons, mechanisms) are linked when they share the boss's stages. Skill-only phases are counted; hidden
  reserve copies are told apart from mechanisms.
- Body parts listed per prefab, with renderer and slot maps in `parts.json`; transition effects the assets hold are named.
- Complete-boss export (every phase and form in its own folder, companions on request); manifests record members,
  relations, evidence, encounters, parts and references. Shadows export their identity's battle assets.
- Mirror Dungeon elite roles are marked inferred; enemies nothing classifies are Unknown; Ordeal monsters classified.
- Frame-object motions, the game's third animation representation (beside sprite clips and Spine): frame objects
  switched by the clips' active-state curves, read into the shared clip model (`limbex/framemotion.py`) so preview,
  sequences and export need nothing new. Intact / destroyed part states from the prefab's part map, part isolation
  in the inspector, per-sprite pixels-per-unit; Brazen Bull, the Knight of Despair, Headless Ichthys, Golden Apple,
  Kromer's second phase, the Dreaming Electric Sheep and the Tied King among them.
- Observation Logs matched by name too (a log keyed by another copy of the same Abnormality), including the
  Railway's "Refracted" copies and "<abnormality>::<part>" units.
- `tools/audit_enemies.py`: catalogue and export audit, with animation coverage reported apart from sprite
  extraction.
- Linux package: the frontend is built against glibc 2.28 (AlmaLinux 8); the 0.3.0 binary actually needed 2.38.
- Benchmark: busy-core peaks over one-second windows, capped at the logical CPU count.

### Known gaps

- Spine enemies (the Red Buddha, part of Jeanne's third phase) aren't previewed (their Spine data exports).
- Story boss stages don't say which unit is the boss; those appear as "In a boss fight".
- 81 enemies stay Unknown where nothing in the data classifies them.

## 0.3.0 — 2026-12-19

First release of the desktop workbench. Identities and E.G.O are the supported scope; other categories are
experimental.

### Added

- Animation sets for every character: actions from the game's motion slots with their skill names, coin chains,
  alternate-form prefabs selectable as a form, independent parameters (weapons, bullets, kill endings, upgraded
  versions), additional actors joining other units' skills, and parts placed where the game draws them.
- E.G.O animations: each skill's own view, timeline sets (seven bullets, distinct skills in one view), the
  corroded unit; battle-cinematic entries folded under their E.G.O.
- Animation export: the variant on screen, one action, or every valid variant, as PNG frames, sprite sheets, WebP
  or GIF, at 12–60 fps and 50–200 % scale, with timing, labels, effect windows, audio and timeline events in
  `animation.json`. Frame counts are shown before writing.
- Raw particle-system export: systems, renderers, materials, textures, meshes, transforms and timing.
- Curated labels (`limbex/curated/`) with source and confidence, per-kind defaults, and E.G.O → Abnormality links;
  stale labels are reported.
- The inspector marks inferred labels, unconfirmed alternatives and muted branches.
- Experimental tabs: Enemies, Abnormalities, NPCs, Story, Audio.
- Portable mode (`portable.txt`), game and download-cache folders changeable in Settings, a command-line launcher
  in the packages (`limbex-cli`).
- MegaDot + spine-godot compatibility tests (local runtime) covering the whole Spine roster.
- MIT licence for limbex's own code.
- `tools/demo_data.py`: a demonstration data folder (invented characters, art drawn in code) to try the window
  without the game.
- Benchmark script measures Windows memory and busy cores, warm start, cache sizes and an animation export.

### Fixed

- Worker processes could outlive a killed backend (one plain pool skipped the lifetime initializer), and could be
  killed while the backend lived (the parent-death signal was tied to the spawning thread). Workers now watch their
  parent process.
- On a busy machine indexing crawled: the automatic budget counted limbex's own resident memory twice and fell
  below its fixed reservations. The budget now follows available memory (re-read before each heavy job, after idle
  preview workers are released); when even the smallest step doesn't fit, the job pauses and says what it needs
  instead of crawling or pushing other programs into the page file. Settings > Memory sets an explicit limit.
- A first index listed no sound banks until the next rescan.
- Mutually exclusive timeline groups played together (two forms at once); markers-only branches were ignored.
- Export bar contents ran under the folder controls when a category had many content groups.

## 0.2.0 — development, 2026-12-15 to 2026-12-18 (not released)

The app: a raylib window over a persistent Python backend, an incremental SQLite catalog with metadata-only
bundle scanning, a shared memory budget, identity browsing with game-skinned interface, previews, exports with
layouts, archives and manifests, Spine conversion with consented download, layered Spine rigs combined, portable
Windows and Linux packages, and E.G.O art.

## 0.1.0 — 2026-12-15 (not released)

The original command-line exporter: one sinner's art, poses, Spine (converted for Slay the Spire 2), E.G.O art,
effects, voice lines with story subtitles and the UI kit, from your own install.
