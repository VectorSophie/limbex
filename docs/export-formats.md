# Export formats

## Folder layout

Every export goes to the output folder, as a folder or a single archive (ZIP or tar.gz, optionally one archive per
top-level folder). Three layouts:

| Layout | Example path |
|---|---|
| by sinner (default) | `Ishmael/10813_Hanafuda/poses/…` |
| by category, then sinner | `Identities/Ishmael/10813_Hanafuda/poses/…` |
| flat | `10813_Hanafuda/poses/…` |

Non-identity categories go under their own top folder (`E.G.O/`, `Enemies/`, `Encounters/`, `NPCs/`, `Story/`,
`Backgrounds/`, `Resources/`, `Audio/`). Names are made folder-safe ASCII (`Ryōshū` → `Ryoshu`). When a file already exists, limbex keeps both
(adds a suffix), replaces it, or skips it, as chosen in the options. Nothing appears in the output folder until
the export finishes: work happens in `.limbex-partial-<job>` and is moved into place at the end.

## Identity

```
10813_Hanafuda/
  poses/                  battle sprites the identity's animations draw
    <Character>/          another character's frames that appear in its skills (a partner, a summoned actor)
  clips/ timelines/       raw game data, off by default: Unity AnimationClips and skill Timelines as JSON
  portraits/ut1/ ut3/     card and profile art for Uptie 1 and Uptie 3
  skill_icons/
  fx/                     effect sprite sheets
  spine/sd/               battle Spine rigs
  spine/illustration/     illustration Spine rigs
  spine/layers/           the game's separate layers of a layered rig, untouched
  spine/battle/           the battle animations as a Spine rig ("Battle animation (Spine)", off by default; below)
  forms/<Form>/           an alternate-form prefab's own files (mounted, manifested E.G.O…)
  animations/…            assembled animations, sheets and Godot files (below; on by default)
  particles/…             raw particle data (below)
```

Spine rigs: `<name>.json` (the game's Spine 4.0 data, renamed to pair with its atlas), `<name>.atlas`, its pages,
optionally `<name>.skel` (converted, default Spine 4.2.11) and `<name>.rig.json` (how the game layers and places
the rig). See [spine.md](spine.md).

## E.G.O

```
E.G.O/20101_Crows_Eye_View/
  art/awaken/  art/corrosion/  art/
  icons/
  animations/  particles/
```

## Enemies, NPCs

`<name>_<appearance id>/sprites/` (every sprite the prefab reaches), plus `animations/` and `particles/` when
chosen. A boss with phases and forms is exported whole, each prefab in its own folder:

```
Enemies/Don_Quixote_8390/
  sprites/ animations/ particles/   the base (first phase)
  parts.json                        multipart prefabs: part types, flags, the renderers and slots that draw each part (normal / destroyed)
  Phase2_8410/                      a later phase's prefab, same subfolders
  Awaken_8106/                      a transformation or mode copy (also its own entry)
  companions/Gondola_8403/          companion units, summons and mechanisms, when "Companion units" is chosen
```

A Shadow (Peccatulum Invidiae) is exported through its identity: the identity's battle sprites, SD Spine,
animations and particles, under the identity's folder.

A swarm mob (RPG mode) exports its sheet slices, idle / attack / dead, under `NPCs/Swarm/<mob>/`.

## Story

```
Story/CG/<episode>/                CG illustrations
Story/Standing/<folder>/           standing art as its separate parts
Story/Characters/<file name>/
  poses/<expression>.png           each expression assembled on the body (the game's own layer positions and order)
  parts/<layer>.png                every layer: the body, each face_* patch (the pivot marker is left out)
Story/Spine/<scene>/               a story Spine scene: skeleton, atlas, pages (and .skel when converting)
Story/Cutscenes/<prefab>/          an in-battle cutscene's sprites and animations (the prefab pipeline's layout)
Story/Dialogue/<episode>/
  <story>.txt  .kr.txt  .jp.txt    the lines in order, places as headings, "Speaker: line"
  <story>.json                     the same with every language, speakers, places, voice clips, and where it was placed
  <story>.srt  .kr.srt  .jp.srt    voiced stories only: the voiced lines, timed back to back over their clips
```

The subtitles follow the voice clips in order (what plays if the clips are played one after another); the game times
a scene by its script, which limbex doesn't simulate. A story without a voice gets text and JSON only.

## Backgrounds

```
Backgrounds/Battle/<map>/
  <composite>.png                  the map as the game flattens it (_defaultMapSprite, 2000×1200)
  layers/                          its layer sprites, when "Map layers" is chosen
Backgrounds/Story/<episode>/       story backgrounds
```

## Resources

`Resources/<category>/<name>_<key>/`: the entry's sprites (a status effect's icon, a banner's parts, an announcer's
portrait and frames…), named after the game's localized name where it has one.

## Encounters

```
Encounters/<mode>/<where>/<name>_<stage>/encounter.json
```

`encounter.json` is the stage as limbex reads it: mode, where (Canto, theme pack, line, raid, floor), level, turn
limit, story scenes, and every wave with its battle map, music and units (id, count, level, place, name, the Enemies
entry). `exported_with` lists the entries exported with it:

- **Battle map** (default): the map's Backgrounds entry.
- **Enemies (complete)** (off by default): every unit's Enemies entry, with the content chosen for Enemies.

Those are written once in their own folders (`Backgrounds/…`, `Enemies/…`) however many selected stages share them;
the manifest lists their files under their own keys.

## Audio

`Audio/<category>/<bank>/<clip name>.wav`.

## Animations

Written per action and variant:

Animations are on by default. Each action is written as a sprite sheet unless you choose otherwise; frame-by-frame
PNGs only when picked (a long skill is hundreds of frames).

```
animations/[<form>/]
  spriteframes.tres       Godot 4 SpriteFrames: every action, frames as AtlasTextures of the sheets  (sheet format)
  animated_sprite.tscn    an AnimatedSprite2D using it, its origin at the character's pivot         (sheet format)
  <action>/[<variant>/]
    sheet.png [sheet_2.png …]  frames on sheets of at most 8192 px a side   (format "sheet", default)
    sheet.json [sheet_2.json …] Aseprite-style JSON per page (array layout, frameTags, pivot in meta)
    frame_0000.png …       PNG frames                                     (format "png")
    animation.webp / .gif  animated                                       (format "webp" / "gif")
    animation.json         always
```

The basic poses (`Default` = idle, `Move`, `Guard`, `Evade`, `Damaged`, `Dead`) are actions too; in the game they
are single poses. In Godot, drop the `animations` folder into a project and instance `animated_sprite.tscn`: every
action shares one canvas and pivot (AtlasTexture margins, no padding pixels), so switching actions doesn't jump.
The sheet JSON follows the layout Aseprite and TexturePacker write, which Godot, Phaser and Unity importers read.

All frames of one animation share one framing: the union of every frame's extent, so the character doesn't jump
when cropped differently. Background and camera-space layers are left out. The background is transparent.

`animation.json`:

| Field | Meaning |
|---|---|
| `name`, `action`, `variant` | what this is; `variant` joins the chosen parameter values |
| `label`, `variant_label` | human labels (game or curated), per language |
| `choice` | `{parameter: value}` for this variant |
| `params` | every parameter of the action: values, `basis` (`object`, `family`, `unknown`, `condition`), muted values, labels, curated `confidence` and source |
| `timelines` | the game timelines it was assembled from, in order |
| `format`, `fps`, `frames`, `duration`, `scale` | timing and size |
| `pivot` | the character's anchor point in frame pixels |
| `frame_size`, `sheet` | frame size, and each frame's `[x, y, w, h]` on its sheet page |
| `pages`, `sheet_page` | the sheet files, and which page each frame is on |
| `effects` | `[{t, d, target}]`: when each effect object is switched on and for how long |
| `audio` | `[{t, d, event}]`: FMOD events with timing |
| `events` | timeline markers: moves, knockbacks, stuns, camera shakes, with their parameters |
| `note` | what isn't drawn (particles, events) |

Frame rate (12/24/30/60), scale (50/100/200 %) and format are export options. In the inspector, **EXPORT THIS**
writes only the variant on screen and **EXPORT ACTION** every variant of that action; the main Export with
"Animations" ticked writes every valid variant of every action.

## Battle animation as Spine

Limbus battle animation isn't Spine: it swaps whole-body poses frame by frame and moves a few layers (weapons,
detached parts, effects). "Battle animation (Spine)" rebuilds it as one Spine 4.2 rig, so it plays in any Spine
runtime: Slay the Spire 2 and Godot with spine-godot, Unity, web.

```
spine/battle/  (forms/<Form>/spine/battle/ for each form)
  <name>.json            Spine 4.2 skeleton: a "body" slot whose image changes per pose, one bone + slot per layer
  <name>.skel            converted, when the Spine converter is enabled (Spine export options)
  <name>.atlas, <name>.png [<name>_2.png …]   the images packed on pages of at most 4096 px
  images/f0.png …        one PNG per attachment: Spine's Import Data rebuilds an editable project from these
```

Every action is an animation under its game name (`Default` = idle, `Move`, `Guard`, `Evade`, `Damaged`, `Dead`,
`S1`…, `Parrying`, `DuelWin`, variants joined with `_`), with the game's own timing; pose and layer changes are
stepped keys, as in the game. Effects drawn by particle systems and camera moves aren't part of the rig. Checked by
loading the converted rigs in spine-godot on MegaDot 4.5.1 (Slay the Spire 2's Godot). Slay the Spire 2 plays its own
animation names; rename the ones it calls (in Spine, or ask for a mapping once the names are known).

## Particle data

```
particles/[<form>/]
  systems.json    every ParticleSystem the prefab reaches: object path, transform chain (local position, rotation,
                  scale up to the root), every module as stored, its renderer, material ids, mesh ids;
                  and the materials: shader name, textures (with scale/offset), floats, colours, keywords
  textures/       the materials' textures as PNG
  meshes/         renderer and shape-module meshes as OBJ
  timing.json     per action and variant: the effect windows, so a system can be placed in time
```

This is Unity's own data, unprocessed; nothing in limbex simulates it.

## Manifest

`limbex-manifest.json` at the top of the export (on by default):

```json
{
  "engine": "0.3.0",
  "created": "2026-12-19T14:03:11",
  "options": { "container": "folder", "layout": "sinner", "png": "fast", "formats": "original", "...": "..." },
  "items": [
    { "kind": "identity", "key": "10813",
      "files": [ { "path": "Ishmael/10813_Hanafuda/poses/…png", "bundle": "…", "path_id": 6004…,
                   "role": "owns" }, "…" ] }
  ],
  "failed": [ { "kind": "identity", "key": "…", "code": "spine_incomplete", "message": "…" } ]
}
```

`role` is `owns` (drawn by the entity's own renderers), `references` (drawn but owned elsewhere, such as another
character's frames), `derived` (made by limbex: converted `.skel`, combined skeletons, assembled animations), with
`sources` naming what a derived file was made from. Paths are relative to the export root.

Enemy items also carry what the files belong to:

```json
{ "kind": "enemy", "key": "8390_RealDon_1pAppearance", "files": ["…"],
  "members": [ { "appearance": "8410_RealDon_2pAppearance", "relation": "phase", "phase": 2, "label": "Phase 2",
                 "container": "…/8410_RealDon_2pAppearance.prefab", "units": [8410, 1240],
                 "evidence": ["name suffix phase 2"], "folder": "Phase2_8410" }, "…" ],
  "encounters": [ { "mode": "story", "context": "Canto VII", "role": "boss", "place": "main", "featured": null,
                    "basis": "game" }, "…" ],
  "parts": { "8390_RealDon_1pAppearance": [ { "id": 839001, "type": "BODY", "destroyable": false, "...": "..." } ] },
  "member_of": [ { "key": "…", "relation": "transformation" } ], "ref": { "kind": "identity", "key": "10204" } }
```

`members` lists the base, its phases and forms, and its companions, each with the evidence that links it and the
folder its files went to. `member_of` is present when the item belongs to another boss, and `ref` when its assets are
another entity's (Shadows). See [enemies.md](enemies.md#phases-and-forms).

`failed` lists anything that didn't export or would be unusable, for example a skeleton whose atlas lacks regions
a runtime would need (`spine_incomplete`); limbex reports it instead of writing a file that looks fine but won't
load.
