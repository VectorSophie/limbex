# Animation sets and variants (identities, E.G.O, later enemies/abnormalities) — design for review

## Why
Users pick animation *conditions* (Magic Bullet → Corrosion → Bullet 7, Index Yi Sang → Sizzling Wound → Lance) without
limbex simulating combat. Today previews are a flat list of clips plus chained timelines; special identities and E.G.O
need forms, actions and variants, the same way for every category.

## What the game data gives us (surveys 2026-12-18)
- **Actions**: `CharacterAppearance.motionList` maps motion slots to timelines (7..16 = S1..S10, 24..26 = S11..S13, 17
  Parrying, 20-22 Special, 23 ParryingLose, 37 DuelWin, 43 DuelTie, 45 Retreat, 48 Reload, 49 RoundEnd, 1/2/3/5 Dead/
  Evade/Guard/Move); skill static data (`skillMotion`) maps skills to slots; skill names come from localization.
  E.G.O: `SkillViewEGO_<actionScript or skill id>` per skill; `ErosionAppearance_<corrosion skill>` for the corroded unit.
- **Variants**:
  - Timeline GroupTracks: numeric groups = alternatives the game picks between (`0/1/2`), named groups = conditions
    (`UnitID_<partner>`, `Follower_0`, `Upgrade`, `KnockBack_true/false`, `isErode`, `cartridge`, `B/R/Y`, `on/off`,
    `promotion_Before/After`).
  - Sequences: E.G.O intro + `_timelineList` (one entry per coin execution, reuses included), jump markers,
    `_bulletTimelineInfos[0..6]` (Magic Bullet), `yinglog_1/2` (Tears of the Tarnished Blood), ally/enemy lists.
  - Clip families: `_Right` (separately drawn facing art), `Phase2_*`, `_1/_2`, `_Off`, `_Helmet/_None`.
  - Forms: second SD prefabs (`_Ride`, `_Awaken`, `_CastOff`, `_CP9`, `_C6`, `_Mask`, `_Perfect`); transformed
    appearances (Shadow-vested Bladesinger → skin 30501 prefab).
  - Overlays: buff tables (keyword × stack → objects: Outis's sword parts, Hanafuda cards, auras).
- **Not in data**: which group index / branch the game picks and why (game code). Those meanings need labels.

## Model (one for every category)
```
AnimationSet(entity)
  forms:    [{id, label, source prefab, kind: main | alternate | transformed}]
  actions:  [{id, label (player-facing skill name), group: idle/move | skills | defense | reactions | team-up | extra,
              internal: {slot, skill ids, timeline names, clip names}, kind: clip | sequence}]
  params:   per action: [{id, label, values: [{id, label}], source: game | curated | inferred}]
            e.g. Form, Facing, Weapon, Bullet, Variant n, Outcome, Partner, Target count
  resolve(action, choices) -> Sequence
Sequence: actors (body, partners, props) x tracks of timed clip segments, layer/effect activations, markers,
          audio events, camera; frames sampled by one engine for preview, assembled-frame and video export.
```
- **Generic discovery** fills forms/actions/params from the patterns above (no per-identity code).
- **Curated overlay** (small JSON per entity in the repo, game knowledge only, no assets) adds human labels where the
  data has none: Index Yi Sang S1-S9 → weapons, Phase2 → "Sizzling Wound", group meanings once established.
  Every label carries its source (game / curated / inferred) and stays overridable.
- Internal identifiers always available (advanced view, manifests).
- Exports: any action × chosen params, or "all variants", through the same Sequence.

## Inspector (sketch)
```
[ART | SPRITES | ANIMATION]                      ← card art, raw sprites, full animation (E.G.O alike)
ACTIONS  Skills ▾  S1 Enwrap 330 Times · S2 … · S3 … · Furioso-Replica
         Defense ▾ … · Reactions ▾ … · Extra ▾ Transformation, Duel win …
stage
PARAMS   Form: Wound-casing Mask | Sizzling Wound   Weapon: Random | Hatchet … Scythe   Facing: L | R
▶ ❚❚  ⟲ loop  0.25× 0.5× 1× 2×   ─────●────── 1.42 / 2.85 s        (advanced: internal names)
```
Ordinary identities show only ACTIONS and the playback bar.

## Engine gaps to fix first
`timeline.read` must read `m_InfiniteClip` (E.G.O bodies) and the timeline's own `m_MarkerTrack` (jumps, voice,
targets); motion-slot mapping replaces the `_Timeline_<n>` name heuristic; numeric/named groups must be kept apart
instead of merged (Index Yi Sang's normal and Phase2 tracks currently play together).

## Out of scope now
Combat simulation, branch probabilities, particle rendering (raw data preserved separately).
