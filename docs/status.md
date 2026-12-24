# Status

Snapshot as of 2026-12-24, version 0.5.1. The 0.3.0, 0.4.0rc1, 0.4.0 and 0.5.0 releases remain published. Every "verified" below was run and checked, with the test
or procedure named; "implemented" means the code exists and its unit tests pass, but it hasn't been exercised in
that setting.

## Release scope: identities and E.G.O

| Area | State | Evidence |
|---|---|---|
| Discovery and index | all 211 identities and 118 E.G.O browsable, named in EN/KR/JP, with card art and animations | coverage audit over the full catalog; game-backed suite |
| Battle animations | actions from motion slots, coin chains, alternate forms, independent parameters, conditional branches, additional actors, placed layers | game-backed regression suite, 63 tests ([animation-pipeline.md](animation-pipeline.md#regression-cases)) |
| E.G.O animations | skill views per skill, timeline sets (bullets, distinct skills), corroded unit, cinematic variants folded under their parent | game-backed tests |
| Exports | sprites, portraits, icons, effects, Spine (original + converted, layered rigs combined), animations (PNG/sheet/WebP/GIF), particle data, manifest | game-backed tests; preview/export pixel identity test |
| Spine compatibility | the whole roster loads in MegaDot + spine-godot 4.2; Hanafuda pairing report reproduced and guarded | `tests/test_megadot.py` (local runtime) |
| Curated labels | 13 entities labelled plus a label for every E.G.O's Threadspin pair, 106 E.G.O→Abnormality links, all shipped in the wheel and packages | installed-wheel check, package smoke test |
| Process lifetime | no worker outlives a killed window, backend or test run; none dies with its spawning thread | `tests/test_lifetime.py`, backend crash test; manual kill tests on Linux |

## 0.4 enemy audit (2026-12-20, 0.4.0rc1)

`tools/audit_enemies.py` over all 575 entries. Animation coverage and sprite extraction are counted separately.

**Animation coverage:**

- **572 entries have clips.** 560 have playable actions (what the inspector offers and the animation export
  selects). The other 12 are companion props and mechanisms (swords, candles, the gondolas, Yinglong's pin, the
  Projector, the Generator) whose only clips aren't named for a motion slot; they show as raw clips.
- **Frame-object motions** animate 55 entries, and 36 have intact / destroyed part states.
- **No clip** (3): Moby Dick's Heart (no AnimationClip at all), the Portrait (only effect-animator clips), the Red
  Buddha (Spine). One form isn't previewed: Jeanne's third phase (Spine). Since rc1 both Spine cases export their
  skeletons, and they load in MegaDot. The full list of unsupported cases is in
  [animation-pipeline.md](animation-pipeline.md#unsupported-animation-cases).

**Sprite extraction:** every entry plans and exports (sprites, particle data, companions): 59,487 files, 0
failures, 0 entries without files, every manifest path present.

**Rendered animations:** the representative bosses and frame-object cases plus a seeded sample of 40 (60
entries): 94,520 frames, 0 failures. Yinglong's pin wrote none, since its clip isn't an action.

**Preview/export consistency:** an exported frame of Brazen Bull's S1 is pixel-identical to the inspector's, on
Linux and on Windows from the release package (`tests/test_game.py`, `limbex-wincheck`).

## 0.5 categories

Each tab works end to end and has game-backed tests; counts from the workstation's install (2026-12-21; the laptop's newer game build has a few more).

| Category | Coverage | Works | Known gaps |
|---|---|---|---|
| Enemies | 576 entries (later phases merged into their boss; 96 Shadows referencing their identity) | per-encounter roles, community tiers, phase / form picker, companions, part states, frame-object motions, skill names | Spine enemies (the Red Buddha, Jeanne's third phase) export their skeletons but aren't previewed; story stages don't name their boss; 85 entries Unknown |
| Encounters | 7,230 stages: Cantos, Intervallos, events, Walpurgis Nights, Mirror Dungeon (season 8 structure; older seasons as unlisted stages), Railway, Reflectrial, Schemacraft, Luxcavation | waves with maps and units, unit → Enemies navigation, map preview, stage data export, complete exports (maps and units once) | 27 stage nodes have no title in the data (named by their units); 21 Canto X battles have no stage data in this install |
| NPCs | 191 prefabs (155 named in EN/KR/JP) and 45 RPG swarm mobs | animations; swarm mobs on their data timing | 36 prefabs have no localized name (folder names) |
| Story | CG and standing-art folders, 382 story characters, 10 story Spine scenes | expressions assembled from the layers, exports of poses and parts | story Spine is exported, not previewed; Arknights collaboration characters have no art left in the install |
| Backgrounds | 335 battle maps, story backgrounds | the game's flattened composite, layers export | — |
| Resources | 9,613 sprites in 17 categories | names from localization (status effects 96 %, skills 93 %, gifts 99 %) | loading, chapter and stage art have no names in the data |
| Audio | 920 banks by category | playback with EN/KR/JP subtitles: story banks in scene order with speakers, identity voice lines, announcers; verified on Windows by the maintainer (0.5.0rc2) | sound effects and music have no subtitles (none exist) |

## Responsiveness (0.5)

Measured before / after on the laptop's packaged builds and the workstation's window
([performance.md](performance.md#interactive-latency-05x)): a warm launch answers its first catalog query in
0.5–0.8 s (was 2.5 s, followed by a 99 s rebuild on every launch); details 2.6 ms; going back to a tab one frame.
Remaining: uncached animation previews of large identities and E.G.O take 1.6–3.5 s on the laptop; the
Encounters and Resources tabs take 130–170 ms on their first visit.

## Updates and first launch (0.5.1)

Incremental reconstruction and progressive first launch, measured on both machines
([performance.md](performance.md#updates-first-launch-and-heavy-jobs-051)): an update rebuilds only the categories
whose recorded inputs changed (an art bundle: 2 s; a localization file: 13 s; a full rebuild: 36 s on the
workstation); a first launch on the laptop opens Identities at 158 s instead of everything at the end (300 s).
Cancelling exports and rebuilds, damaged-catalog recovery and 0.5.0-catalog migration are verified. **A real game
update** (the 2026-12-17 patch) applied incrementally gives a catalog identical to a fresh build of the patched
install ([game-data-notes.md](game-data-notes.md#game-updates-the-2026-12-17-patch-measured-2026-12-24)). On the
16 GB laptop in use, warm launch, a 0.5.0-catalog migration and a full export alongside the window all completed
with at least 1.9 GB free (they were stopped by the watchdog before memory-aware previews and exports).

## Platforms

| Platform | State |
|---|---|
| Linux x86-64 (development) | verified for 0.5.1: unit suite (270 passed), game-backed suite (97 passed); package smoke test; the window from the package with game data not yet run for 0.5.1. For 0.5.0: unit suite (239 passed), game-backed suite (94 passed; MegaDot tests run separately), the scripted window run (every tab clicked, selections, search), package smoke test and display from the package; the frontend is built against glibc 2.28 (AlmaLinux 8 container) |
| Windows 11 x64 | **verified** for 0.5.1: build, unit suite (268 passed, 3 platform skips), package smoke tests from Korean and Japanese paths, and the hidden window driven by script (warm launch, migration, during an export). For 0.5.0, on a 4-core / 16 GB laptop: MSVC build, unit suite (237 passed, 3 platform skips), wheel install outside the checkout, portable ZIP, smoke tests from Korean and Japanese paths, backend latency from the packages. The maintainer's interactive pass covered 0.5.0rc2 (tabs, entries, audio playback and subtitles) after rc1's tab-switch crash was fixed |
| macOS | unverified; source builds should work with explicit folders |

## Known limitations

- Particle systems, timeline movement (knockback) and cameras are exported as data, not rendered.
- The command-line exporter covers identities only; other categories are in the window.
- The window's frame-level responsiveness was measured on the workstation (software rendering); on the laptop the
  backend and IPC were measured from the packages, and the window was judged interactively.
- The Spine converter is Windows-only as a download; on Linux it must be built from the submodule or picked.
- Branch meanings come from data structure; where the game's code decides (which group plays when), labels are
  curated and marked with their confidence. Unknown alternatives are shown under internal names, marked
  "(unconfirmed)".
- The `promotion_Before` / `promotion_After` pair on every E.G.O is labelled as Threadspin below / from III: inferred
  from the game's symbol names and community documentation, not confirmed.

## Not done

Before 1.0 (see the roadmap in the [README](../README.md#roadmap)): previewing Spine (enemies, story scenes);
faster first previews of large identities and E.G.O; an "archived event" grouping, which the game's data doesn't
support directly (retired events keep their data but nothing marks them ended; see
[game-data-notes.md](game-data-notes.md#retired-content-the-arknights-collaboration)).
