# Asset discovery

How limbex finds what belongs to what in a Unity game it has no source code for. The examples are from Limbus
Company, but the approach applies to most Unity titles that ship content as asset bundles.

## Where the files are

A Steam install of the game holds the executable, the code (IL2CPP), localization and a few base assets:

```
Limbus Company/
  LimbusCompany_Data/
    Assets/Resources_moved/Localize/{en,kr,jp}/*.json      text, names, skill descriptions
    StreamingAssets/Assets/Sound/FMODBuilds/Desktop/*.bank  sound (FMOD)
    il2cpp_data/Metadata/global-metadata.dat                class and field names of the game code
```

Almost all art and animation is downloaded by the game on first launch into Unity's cache:

```
%USERPROFILE%\AppData\LocalLow\Unity\ProjectMoon_LimbusCompany\
  <bundle hash>/<version hash>/__data          one UnityFS asset bundle each (1,678 of them)
```

Neither location is guaranteed. Steam libraries can be on any drive (listed in `libraryfolders.vdf`); Proton puts
the cache inside a Wine prefix (`steamapps/compatdata/1973530/pfx/drive_c/users/steamuser/AppData/LocalLow/…`);
people copy folders between machines. limbex searches the known places and always lets the user point at the
folders directly ([configuration.md](configuration.md)).

## What a bundle contains

A UnityFS bundle is a header, a block table and compressed blocks (LZ4 or LZMA). Decompressed, the blocks hold
one or more *serialized files* (CAB-…), each a table of objects, plus *resource files* (`.resS`, `.resource`)
holding raw texture, audio and video bytes that objects point into.

```
__data (UnityFS)
├── CAB-30c4…            serialized file: object table + type trees
│   ├── GameObject  "10808_Ishmael_AhabAppearance"   path_id 6004…
│   ├── MonoBehaviour  CharacterAppearance           path_id 2259…   ─┐ PPtr {file_id, path_id}
│   ├── AnimationClip  "Ishmael_Ahab_S3"                              │ file_id 0: this file
│   ├── Sprite  "ahab_ism_12"  ──► texture in CAB-9f1e… (file_id 2) ◄─┘ file_id n: the n-th external CAB
│   └── AssetBundle  (container paths: "Assets/…/10808_….prefab" → path_id)
└── CAB-30c4….resS       texture bytes
```

Objects refer to each other with *PPtrs*: `(file_id, path_id)`. `file_id 0` is the same serialized file; any
other value indexes the file's list of external references, which name other CABs, which live in other bundles.
The `AssetBundle` object maps human-readable container paths (`Assets/Resources_moved/Prefab/SD/…`) to path ids.
Type trees describe every object's fields, including the game's own MonoBehaviour classes, by name.

## Indexing: metadata only

Opening a bundle normally decompresses all of it. For indexing that is wasteful: a 327 MB bundle took 4.7 GB of
memory to open, almost all of it texture data the index never looks at. `limbex/bundlehead.py` parses the bundle
header and block table itself and decompresses only the blocks that hold serialized files, never the resource
files. The same bundle indexes in about 0.3 GB. Anything it doesn't understand (plain `.assets` files, unusual
flags, truncated files) falls back to UnityPy's full loader, so correctness never depends on the shortcut; a run
over all 1,678 bundles produced a catalog identical to the full loader's (838,121 rows, every CAB and reference).

Per bundle the index stores:

| Table | Contents | Used for |
|---|---|---|
| objects | bundle, path_id, type, name, container path | finding prefabs, sprites, static data by name or path without opening bundles |
| CAB map | serialized file name → bundle | resolving external PPtrs to the bundle that holds them |
| dependencies | the CABs each bundle references directly | memory estimates; loading the right extra bundles |
| signature | size and modification time | incremental rescans |

Then limbex reads the game's static data (JSON TextAssets under `static-data/`: identities, E.G.O, skills,
enemies…) and localization, and builds the browsable entities.

## Following references instead of file names

The tempting approach is to export by name: every sprite whose name contains `ahab`. It fails constantly:

- **Names are inconsistent.** The game spells sinners several ways in its own files (`Ishmeal`, `Heathclif`).
- **Bundles are shared.** Four Ishmael identities live in one bundle; a sprite sheet can serve several identities.
- **Other characters appear.** A skill animation can draw a partner, an enemy version or a summoned actor whose
  sprites sit next to the identity's own.
- **Names repeat.** Every E.G.O view prefab has clips called `Recorded`, `Recorded (1)`… Only path ids identify them.
- **Indirection.** An E.G.O skill can play the view prefab of a different skill (`actionScript` in its skill
  data); early E.G.O point one view over (skill 2010111 plays `SkillViewEGO_2010121`).

So limbex starts from what the game itself starts from and follows PPtrs:

```
static data: identity 10808 ──► appearance prefab "10808_Ishmael_AhabAppearance"
   │                                 │ components
   │                                 ├── CharacterAppearance.motionList[slot] ──► TimelineAssets per coin
   │                                 ├── Animator / AnimationClips ──► Sprites ──► Textures
   │                                 ├── SkeletonAnimation / SkeletonGraphic ──► Spine data, atlas, pages
   │                                 └── effect objects, particle systems, materials
   └── skills ──► skillMotion (which slot plays the skill), localized names
```

`identities._reachable(root)` walks every PPtr from the prefab root across bundles (via the CAB map) and stops at
sprites, textures and sprite sheets, so one shared sheet doesn't drag in every identity that uses it. What's
reached is what the identity's prefab can actually draw.

## Ownership

An export has to decide which files belong to an identity and which it only uses. limbex records, per sprite:

- **owns**: drawn by the identity's own renderers and clips;
- **references**: drawn, but owned elsewhere (a shared effect sheet, a partner who appears in a skill);
- **other character**: a different character's frames inside this identity's animations, exported under
  `poses/<Character>/` and named from the game's character table.

The manifest carries the role and source bundle of every file. This is what keeps, for example, Hanafuda's
partner sprites out of Hanafuda's own folder while still exporting the clips that show them.

## Alternate forms and variants

Some identities have more than one prefab: a mounted form (`…_RideAppearance`), a manifested E.G.O form
(`…_AwakenAppearance`). The game references them from code, not from the main prefab, so reference-following
alone misses them. The rule is structural: a prefab named `<main prefab stem>_<Form>Appearance` is a form of that
identity. Forms are listed in the inspector and exported under `forms/<Form>/`.

Variants inside an animation (weapons, kill endings, bullets) come from Timeline data; see
[animation-pipeline.md](animation-pipeline.md).

## Categories beyond identities

The same machinery serves every tab. Each entity is anchored on something the game data names:

| Category | Anchored on | Named by |
|---|---|---|
| Identities | `personality` static data → appearance prefab | localization `Personalities` |
| E.G.O | `ego` static data → skill ids → `SkillViewEGO_*` view prefabs, `ErosionAppearance_*` | localization `Egos`, Abnormality from the skills' `abName` |
| Enemies / Abnormalities | `enemy` / `abnormality-unit` static data → `appearance` prefab; also every prefab in the category's folder, even if no unit names it | localization `Enemies` |
| NPCs | prefabs under `RPGSystem/NPC`, `RPGSystem/Characters` | folder names |
| Story | sprite folders under `Story/CG`, `Story/StandingModel`, `Story/StandingSprite` | folder names |
| Audio | FMOD banks in the install | bank names |

Prefabs that no static data points at stay browsable under their internal name instead of disappearing: new
content shows up after a game update before anyone has written a label for it.

## Game updates

```mermaid
flowchart TD
    S[start / Rescan] --> L[list bundles in the download cache]
    L --> C{size + mtime same<br/>as in the catalog?}
    C -- yes --> K[keep rows]
    C -- no / new --> R[metadata-only scan] --> T[replace this bundle's rows<br/>in one transaction]
    R -- read error --> E[keep old rows, record in scan_error]
    L --> D[bundles gone from disk] --> X[drop their rows]
    K & T & X --> N[rebuild entities from static data + localization]
    N --> P{preview's source bundles<br/>changed?}
    P -- yes --> V[rebuild preview on next view]
    P -- no --> U[reuse cached preview]
```

Each bundle's signature is its size and modification time. A rescan re-reads only bundles whose signature
changed, replaces their rows in one transaction (nothing is deleted up front, so a crash mid-rescan loses nothing),
drops rows of bundles that disappeared, and records bundles that failed to read without discarding their previous
rows. Previews remember which bundles they were built from and are rebuilt when any of them changes. A warm rescan
with nothing changed takes about 7 seconds.

Because discovery follows references and structural rules rather than lists of known names, a new identity or
E.G.O needs no code change: it appears with its animations, forms and variants as soon as the game ships it.
Curated labels ([CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-curated-label)) add human names later; they never
decide what exists, and labels that no longer match the data are reported as stale.
