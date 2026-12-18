# Spine

Limbus Company uses Spine (4.0) for illustrations, cut-ins and some idle animations. limbex exports the game's
Spine data as files any Spine runtime or tool can use, converts it to binary `.skel` for runtimes that need a
newer version, and checks the result. This page explains how those files fit together, what goes wrong, and two
problems that shaped the current design.

## Skeleton, atlas, pages

```
hanafuda_ishmael.json   (or .skel)   bones, slots, skins, attachments, animations
        │ attachment "back_hair" → region "back_hair"
        ▼
hanafuda_ishmael.atlas               region "back_hair": page 2, x/y/w/h, rotation, offsets
        │ page "hanafuda_ishmael_2.png"
        ▼
hanafuda_ishmael_2.png               the texture page
```

How the game pairs them, and how files must pair for runtimes:

```mermaid
flowchart LR
    subgraph game [in the game's bundles]
        SDA[SkeletonDataAsset] --> SJ[TextAsset: skeleton JSON<br/>named 'skeleton']
        SDA --> AA[AtlasAsset] --> AT[TextAsset: atlas<br/>'04_seven_ryoshu.atlas']
        AA --> MT[materials] --> TX[textures]
    end
    subgraph files [exported files: paired by name]
        F1["04_seven_ryoshu.json"] --- F2["04_seven_ryoshu.atlas"] --- F3["04_seven_ryoshu.png …"]
    end
    SJ -- renamed after its atlas --> F1
    AT --> F2
    TX --> F3
```

A skeleton names its attachments; the atlas maps attachment (region) names to rectangles on texture pages. Runtimes
and tools pair a skeleton with an atlas **by file name**: `x.json` with `x.atlas`. The game doesn't: in Unity, a
`SkeletonDataAsset` holds a reference to the skeleton TextAsset and to an `AtlasAsset`, which references the
atlas TextAsset and its materials. 149 of the game's skeletons are paired with atlases of a different name (a
skeleton called `skeleton` with an atlas called `04_seven_ryoshu.atlas`).

Weighted meshes complicate the picture: a mesh attachment's vertices are bound to several bones with weights, and
the skeleton stores bone indices. Anything that reorders or merges bones must remap those indices.

## What limbex writes

For each Spine rig an identity uses, from the game's references:

- the skeleton as the game stored it (`.json`), renamed so a runtime finds its atlas by name
  (`identities.pair_atlases`); an atlas that dresses several skeletons is copied under each skeleton's name;
- the atlas and every page it names, including pages stored in other bundles;
- optionally a converted `.skel` (Spine 4.2.11 by default), produced by SpineSkeletonDataConverter and read back
  to check it parses;
- `<rig>.rig.json` describing how the game layers and places the rig's skeletons.

SD (battle) rigs and illustration rigs are exported to separate folders and have separate content toggles, so a
user loading one never picks up the other's atlas by accident.

Every exported folder is then checked the way a runtime's attachment loader resolves it (`spine.check`): every
region, mesh and linked-mesh attachment in every skin must exist in the atlas of the same name, and every page the
atlas lists must exist beside it. A failure is reported in the export result instead of shipping a skeleton that
won't load.

TextAssets are typed by content, not by name: an atlas is recognized by its page/region syntax, a skeleton by its
JSON structure, so a TextAsset named without an extension still lands as the right file.

## Layered skeletons

The game often draws one character from several Spine skeletons stacked in the prefab: a back-hair skeleton
behind the body skeleton, a prop group, an alternate part. Each is a separate `SkeletonAnimation` component on
sibling objects, ordered by sibling index and sorting order. A runtime that loads one skeleton per character (most
mod frameworks) shows only one layer.

limbex reads the layers from the prefab and, for layers that share a coordinate space, folds them into one
combined skeleton:

```mermaid
flowchart TD
    PF[character prefab] --> L1[SkeletonAnimation: back hair<br/>sibling 0]
    PF --> L2[SkeletonAnimation: body<br/>sibling 1]
    PF --> L3[SkeletonAnimation: prop, own offset]
    PF --> L4[SkeletonAnimation: disabled alternate]
    L1 & L2 --> M[merge: shared bones, renamed collisions,<br/>remapped mesh weights, merged draw order]
    L3 --> PB["place@prop bone: exact offset and scale"] --> M
    L4 --> K[kept separate in spine/layers/]
    M --> C[combined skeleton under the main layer's name]
    C --> V{render vs layered original<br/>in spine-cpp 4.0 / 4.2}
    V -- "0 px difference" --> OK[export]
```

- identical bones are shared; colliding names are renamed;
- weighted-mesh bone indices are remapped to the merged bone list;
- draw-order keys from every layer are merged in the game's order;
- a layer the prefab places with its own offset or scale gets an explicit `place@<layer>` bone, and is refused if a
  bone ignores inherited scale (the placement would be wrong);
- layers whose renderer or component is disabled are alternates, not part of the character, and stay separate;
- copies of one skeleton (prop groups) stay layered.

The combined skeleton is the default under the main layer's name; the game's separate layers are kept untouched
in `spine/layers/` (also converted). Combined output is verified by rendering both the layered original and the
combined skeleton with the official spine-cpp 4.0 and 4.2 runtimes: the tested rigs differ by 0 pixels.

## Conversion

SpineSkeletonDataConverter converts Spine 4.0 JSON to 4.2 `.skel`. Its licence (PolyForm Noncommercial) keeps it
out of limbex's packages; limbex downloads the author's pinned release after showing the licence, checks its
SHA-256, or builds it from the submodule in a source checkout. Its input needs some care:

- spine-cpp 4.2 drops an empty default skin while the converter counts it, shifting every skin index after it, so
  the default skin is written first and never empty;
- negative-scale mixes on world-transform constraints are clamped (4.0 ignores them; 4.2 doesn't);
- temporary files get ASCII names, stdin is closed, the run has a timeout and its exit code is checked.

## Runtime validation

Converted skeletons are checked in the engine the main consumer uses: Slay the Spire 2 runs on MegaDot (MegaCrit's
Godot 4.5.1 fork) with the spine-godot 4.2 GDExtension, whose reader requires the skeleton's major.minor version
to match the runtime. `tests/test_megadot.py` exports from the user's install into a temporary Godot project,
imports it headless and loads each skeleton the way a `SkeletonDataResource` pairs them. The whole roster (380
skeletons on 2026-12-19) loads with 0 failures. The runtime itself is never committed; the test runs when
`LIMBEX_MEGADOT` and `LIMBEX_SPINE_GODOT` point at a local copy.

## Case study: Hanafuda in Slay the Spire 2

**Report.** A mod author loading Hanafuda Ishmael's exported Spine data into Slay the Spire 2 got
`Error reading attachment: back_hair` and no character.

**Reproduction.** In headless MegaDot with spine-godot, three pairings of the exported files:

| Skeleton | Atlas | Result |
|---|---|---|
| illustration `hanafuda_ishmael` | its own `hanafuda_ishmael.atlas` | loads |
| SD idle `hanafuda_ishmael_idle` | its own `hanafuda_ishmael_idle.atlas` | loads |
| illustration `hanafuda_ishmael` | the idle atlas | `Error reading attachment: back_hair` (the report, exactly) |

The export was correct; the mod paired the illustration skeleton with the idle atlas, which has no `back_hair`
region. Two files with nearly the same name, from two different rigs, in one folder, invite exactly that mistake.

**Generalized fix.** Rather than special-casing Hanafuda: SD and illustration rigs are exported to separate
folders with separate toggles; every skeleton is renamed to pair with its game-referenced atlas by name; every
folder is checked as a runtime would resolve it; TextAssets are typed by content. The MegaDot reproduction is now
a regression test.

## Case study: Ahab's back hair

**Problem.** Exported for runtimes that load one skeleton per character, Pequod Captain Ishmael (Ahab) appeared
without her back hair.

**Cause.** The back hair is its own Spine skeleton on a sibling object behind the body skeleton; the game draws
both. Exporting each skeleton as a file is faithful to the game but useless to a single-skeleton runtime.

**Generalized fix.** Layered rigs are read from the prefab and same-space layers are combined into one skeleton
(above), with bone sharing, renaming, weighted-mesh index remapping and merged draw order. Separately placed layers
get a placement bone; disabled layers are treated as alternates rather than merged. The combined result renders
identically to the layered original in the official 4.0 and 4.2 runtimes, and the same code serves every layered
identity rather than one.
