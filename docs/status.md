# Status

Snapshot as of 2026-12-20, version 0.4.0. The 0.3.0 and 0.4.0rc1 pre-releases remain published. Every "verified" below was run and checked, with the test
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

## Experimental categories

These tabs work end to end, but haven't had the release scope's validation. Figures from a coverage audit of the
full catalog plus 25 randomly sampled previews per category, 2026-12-19.

| Category | Coverage | Works | Known gaps |
|---|---|---|---|
| Enemies | 575 entries (0.4 in development): appearance prefabs from the regular, focused and support tables, later phases merged into their boss, plus 96 Shadows referencing their identity | per-encounter roles from stage data, community tiers from namu.wiki, phase / form picker, companions, parts, complete-boss export with relationship manifests | 41 entries animate through frame-object motions the preview doesn't decode yet (exported as sprites); story stages don't name their boss; 85 entries Unknown |
| NPCs | 191 story-mode prefabs | animations for most (22/25), sprite export | names are folder names, not localized |
| Story | 76 CG and standing-art folders | images and export | standing models export as separate parts, not assembled poses |
| Audio | 920 FMOD banks by category | WAV export named by clip | no clip list or playback in the window; bank names only |

## Platforms

| Platform | State |
|---|---|
| Linux x86-64 (development) | verified for 0.4.0: unit suite (222 passed), game-backed suite (86 passed; MegaDot tests run separately: Hanafuda pairing and Spine enemies passed), package smoke test, display checks from the package (skill names, phase labels, multi-mode captions); the frontend is built against glibc 2.28 (AlmaLinux 8 container). The full enemy audit was run on 0.4.0rc1 (see above) |
| Windows 11 x64 | **automated, verified** for 0.4.0 on a 4-core / 16 GB laptop: MSVC build, unit suite (220 passed, 3 platform skips), wheel install outside the checkout, portable ZIP, smoke tests from Korean and Japanese paths. The real-data check passed on 0.4.0rc1's package; on 0.4.0 it was stopped because the laptop was in use (under 1.5 GB free). The maintainer's interactive pass covered 0.4.0rc2 (phases, part states, frame animations, exports) |
| macOS | unverified; source builds should work with explicit folders |

## Known limitations

- Particle systems, timeline movement (knockback) and cameras are exported as data, not rendered.
- The command-line exporter covers identities only; other categories are in the window.
- The Spine converter is Windows-only as a download; on Linux it must be built from the submodule or picked.
- Branch meanings come from data structure; where the game's code decides (which group plays when), labels are
  curated and marked with their confidence. Unknown alternatives are shown under internal names, marked
  "(unconfirmed)".
- The `promotion_Before` / `promotion_After` pair on every E.G.O is labelled as Threadspin below / from III: inferred
  from the game's symbol names and community documentation, not confirmed.

## Not done

Tracked for the next releases (see the roadmap in the [README](../README.md#roadmap)): encounter-based browsing beyond the enemy facets; assembled story standing poses; audio clip
inspection and subtitles; generic UI and background assets in the window.
