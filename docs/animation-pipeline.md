# Animation pipeline

How limbex turns a Unity character prefab into playable, exportable animations, without the game's code and
without simulating combat. The worked examples are Limbus Company identities and E.G.O; the structures (prefabs,
Animators, AnimationClips, Timelines) are standard Unity.

## Two kinds of animation

**Sprite animation** drives most of a battle. Each character is a hierarchy of `SpriteRenderer`s; an
`AnimationClip` swaps which sprite each renderer shows (a "pose" per frame) and moves, scales and toggles
renderers over time. There is no skeleton: a skill is a sequence of whole-body poses plus independently moving
parts (a weapon, an effect sheet, a detached brush head).

**Spine** is used for cut-ins, illustrations and some idle loops: a skeleton with bones, weighted meshes and
its own animation timelines, stored as Spine JSON plus an atlas. limbex exports Spine data and checks that it
loads, but doesn't play it (see [spine.md](spine.md)).

This document is about the sprite side, which is where the hard problems are.

## From prefab to actions

A character's appearance prefab carries a `CharacterAppearance` component with a `motionList`: one entry per
*motion slot*, each listing the `TimelineAsset`s that play for it, one per coin when a skill hits several times.

```
motionList
  _motiondetail 7  (S1)  → [S1_Timeline_1]
  _motiondetail 9  (S3)  → [S3_Timeline_1, S3_Timeline_2, S3_Timeline_3, S3_Timeline_4]   four coins, in order
  _motiondetail 17 (Parrying) → [Parrying_Timeline_1]
  …
```

The slot numbers are stable across characters (7–16 are skill slots S1–S10, 24–26 S11–S13, 17 parrying, 37
duel win, 1/2/3/5 dead/evade/guard/move, …). Skill data says which slot each skill plays (`skillMotion`) and
localization gives the skill's name, so actions get their in-game names: LCB Yi Sang's S1 is "Deflect" without
anyone writing that down. A `CharacterAppearanceFollowProfile` adds the timelines a character plays when it
joins *another* unit's skill (an additional actor); those become `Follow <slot>` actions.

E.G.O are different: each skill plays its own view prefab (`SkillViewEGO_<skill>`), whose component lists the
timelines in fields like `_timeline_Intro` + `_timelineList`, or several named sets of its own
(`_bulletTimelineInfos[0..6]` for a seven-bullet E.G.O, `yinglog_1` / `yinglog_2` for an E.G.O with two
distinct skills). limbex reads those fields generically: any field holding a timeline intro and list is a set,
and sets are a parameter.

## Reading a Timeline

A `TimelineAsset` is a tree of tracks. limbex reads (`limbex/timeline.py`):

| Track part | Meaning |
|---|---|
| `AnimationTrack` clips | an AnimationClip played from `start` for `duration`, entering at `clip_in`, at `time_scale` |
| infinite clip | a clip recorded directly on the track, playing for the whole timeline (E.G.O bodies) |
| binding | which object the track drives, from the PlayableDirector's scene bindings |
| `GroupTrack` nesting | the group path of every track (`promotion_After/back`) |
| markers | timed events on a track or the timeline itself: moves, stuns, camera shakes, jumps |
| effect / control clips | when an effect object is switched on and for how long |
| FMOD clips | audio events with their timing |

Clip names are not unique ("Recorded" in every E.G.O view), so clips are matched to preview data by path id.

## Branches: which groups play together

The difficult part. Timelines contain alternatives the game chooses between in code, and organizational folders
that simply play. Nothing in the data says which is which. Playing everything at once produces nonsense (a
character in two forms at once); treating every group as an alternative drops required layers.

limbex decides per timeline, from evidence in the data (`animset.branches`):

1. **Folders play together.** Groups named like organization (`front`, `back`, `DoNotAdj`, `FX`, `Preview_Fx`,
   `Damage`, camera passes) are layers.
2. **Groups driving the same object are alternatives.** Two groups that both animate the same renderer can't both
   play. Camera objects don't count: two layers can share a camera shake. Evidence: `object`.
3. **Name families are alternatives.** All-numeric siblings (`0`/`1`/`2`), a shared stem (`promotion_Before` /
   `promotion_After`, `UnitID_10316` / `UnitID_11017`), complementary pairs (`Normal`/`Upgrade`,
   `buff`/`nonebuff`, `true`/`false`). Evidence: `family`.
4. **Unknown siblings are exposed one by one.** Groups with unrecognized names that sit side by side become a
   parameter whose values are their internal names. Evidence: `unknown`; the inspector marks them
   "(unconfirmed)".
5. **Lone conditions toggle.** A single `isErode`, `cartridge`, `Upgrade` or `Follower_0` is on or off. Evidence:
   `condition`.
6. **Groups in different coins are sequential.** Only siblings within one timeline compete.

The rules were checked against every timeline of every identity and E.G.O before being adopted. Two things they
deliberately don't do:

- **Muted tracks still count.** The game stores some alternatives muted and unmutes the chosen one in code (one
  identity's entire second form is authored muted), so muting is recorded per value ("(muted)" in the inspector)
  but never used to drop a branch.
- **A naming pattern isn't a meaning.** `promotion_Before`/`After` are alternatives because both drive the
  battle background object; what they *mean* (probably below/above Threadspin III) is a curated, inferred label,
  marked as such.

Each surviving choice becomes a parameter with values; the product of parameters is the set of variants, and only
combinations that exist in the data are generated.

## The model

```
entity
 ├── forms             base, Ride, Awaken …          (separate prefabs)
 └── actions           S1 "Deflect", S3, Follow S8, Awakening, Corrosion …
      └── parameters   form · set (bullet) · knockback · upgrade · unitid …   each: values, basis, muted values, labels
           └── variant = one value per parameter  →  one sequence
```

Every preview clip carries its action, `choice` (one value per parameter) and `params`. Curated files
(`limbex/curated/<kind>/<key>.json`) attach human labels to actions and parameter values, with their source and
confidence; they label what discovery found and never add or remove variants.

## Building a sequence

For one variant, limbex lays out the timelines end to end (coins in order) and collects, per track that plays,
time segments `(start, duration, clip_in, time_scale, clip)`. The body is the track with the most sprite frames;
it is sampled at 30 fps: at time T the latest segment covering T gives a local clip time, and the clip's frame at
that time gives the sprite. Between segments the body holds its last pose, as the game does.

Everything else that draws becomes a *layer* with its own frames:

- other renderers driven by the body's own clips (a weapon, a detached part), placed from the prefab's transform
  hierarchy with the clip's position, scale, rotation and enable curves applied (`preview.place`);
- renderers driven by other tracks (an E.G.O view's effect renderers), placed by composing the clip's curves
  inside its bound Animator with that Animator's transforms up to the prefab root (`preview.view_placer`).

Offsets are expressed in the body sprite's pixels relative to the body's pivot, divided by the body's own parent
scale so layers stay aligned when the whole character is scaled. Trimmed atlas sprites have their pivot corrected
by the trim offset. Draw order follows each renderer's sorting layer and order, front or behind the body. Layers
that are the battle background (`SkillMaps`) or camera-space overlays (`SkillCameras`) are tagged as scenery and
left out of character frames unless asked for.

Events, effect windows and audio events from the played tracks are collected alongside: what is switched on
when, which sound plays when, which move or stun happens when.

## One engine for preview and export

The inspector and the exporter use the same sequence data and the same compositor (`limbex/render.py`):

```
sequence (frames + layers) ──► render.parts(t) ──► [(image, x, y)] back to front ──► window draws them
                                                                                └─► compose() → PNG / sheet / WebP / GIF
```

`render.bounds` computes the union of every frame's parts so an exported animation has one fixed framing, and the
manifest records where the pivot sits in that frame. A test renders a frame through the inspector's path and
compares it with the exported file pixel for pixel.

## What is preserved but not rendered

- **Particle systems.** Every `ParticleSystem` the prefab reaches is exported raw: all modules, its renderer, the
  materials (shader name, textures, floats, colours, keywords), textures as PNG, meshes as OBJ, the transform
  chain and the effect windows of every variant. A survey of 50 characters found about 5,800 systems using 75 custom
  shaders, 59 % of them with custom vertex data, so a faithful renderer is a separate project; the data is there
  for one.
- **Timeline events.** Moves, knockbacks and stuns are recorded with their timing, not applied to positions.
- **Cameras.** Camera tracks and overlays are tagged, not simulated.

The inspector says "Effects not drawn: sprites only" on any animation with effect windows, and every exported
`animation.json` carries the same note.

## Regression cases

Each of these broke a simpler design and is now a test:

| Case | What it exercises |
|---|---|
| A detached brush head animated by its own track | layers placed from transforms + curves, at the right offset, in preview and export |
| An identity with nine weapons and two forms in one prefab | numeric groups as alternatives; forms never mixed |
| A mounted form in its own prefab | forms as a parameter across prefabs |
| An E.G.O with seven bullets, each with its own intro | view-component timeline sets |
| An E.G.O with two distinct skills in one view | named sets |
| A skill with a knockback ending × a normal/upgraded version | marker-only branches; independent parameters |
| A character joining three different units' skills | follow profiles; `UnitID_n` alternatives |
| E.G.O effects far from the character | cross-track placement |
| The same frame in the inspector and the export | one compositor |
