# v0.5 survey: encounter browsing and backgrounds / battle maps

Scope: read-only survey of the install at /data/jackb/limbus-game/game, the static snapshot
(`scratchpad/cls/static_all.json`) and the catalog (`~/.cache/limbex-test/catalog.sqlite`). Scripts are in
`scratchpad/v05/scripts/`. Intermediate data: `scratchpad/v05/presets.json` (census of every BattleMapPreset) and
`scratchpad/v05/story_bg_scenes.json` (story background → scenes that use it).

The counts below come from scripts run on 2026-12-20 against this install.

---

## 0. Data-loading quirks every browser must handle (verified)

- **The `part` table is in the snapshot four times** (8 entries = 4 × {part 1, part 91}). These are per-update files
  `part-a1c9p3`, `part-a1c10p1`, `-p2`, `-p3`. Each later file is a superset of the one before. Canto X (sub 110) has
  4, 5, 7 and 1 nodes in the four copies. `catalog.load_static` concatenates the copies. `encounters.by_unit` copes
  because it de-duplicates, but a hierarchy browser has to **merge by (subchapter id, nodeId)**. It must not take
  `part[0]`. The same applies to any split table.
- **Stage ids are namespaced per table, not global.** 187 ids collide: battle-story/battle-dungeon (72),
  battle-story/battle-ab (84, where a story node really plays both), railway/exp/thread (13), and others. A stage key
  has to be `(table, id)`.
- **A later wave leaves `battleMapInfo` out when it keeps the map.** Example: 912610, where wave 1 has
  `Cp7.5-2_BrokenHotel` and waves 2–3 have no map. 7,231 of 7,589 waves name a map. Carry the last map forward.
  411 stages change map mid-stage (story 70, MD 302, railway 27…).
- **Sync chapter:** sub 9128 (part 91, `isSyncChapter`, `syncChapterId: 110`) mirrors Canto X. `encounters.chapters`
  therefore lists "Canto X" twice, once as mode `story` and once as `event`. Skip sync chapters, or fold them into
  their target.
- **HARD reruns:** 8 part-91 subchapters have `subchapterFeatureList: ["HARD"]` (9112, 9115, 9118, 9121, 9122, 9124,
  9126, 9130). They have no UnlockCode / StageChapterText name of their own. Their `mapIllustId` / `illustSprName`
  names the base subchapter: 9112→9105 (Miracle in District 20), 9118→9109, 9122→9110, 9121→9120 (Pilgrimage),
  9124→9114, 9126→9116, 9130→9119. Today the encounter reader labels these "Intervallo 5.5" and similar. They can get
  a real name "<base name> (Hard)" from data.

## 1. Encounter-based browsing

### 1a. Hierarchy per mode (what the data supports)

| Mode | Levels (data) | Counts | Player-facing names (loc table → key) |
|---|---|---|---|
| Story (Cantos) | `part` 1 → subchapter → `stageNodeList` node → `battle-story` (+`battle-ab`) stage → waves | 11 subchapters (100–110), 2,394 node rows / 616 unique (sub, node) | Part: `StagePartText` `part_<id>` (Inferno; also **part_2 "Paradiso"**, which has no data yet). Chapter: `StageChapterText` `chapter_<region>_<subId>` → chapter / chaptertitle / company / area / timeline (e.g. `chapter_t_106` → "Canto VI – The Heartbreaking", T Corp., District …). Also `UnlockCode[subId].relatedChapterText`. Node: `StageNode[nodeId]` → title / place / desc |
| Intervallos / events / Walpurgis | `part` 91 subchapters, the same node structure. Dungeon nodes (`stageNodeType: DUNGEON`) jump to `dungeonMap[id]` → floors → sectors → nodes (`encounter` = battle / ab_battle / hard_battle / boss / event / save / story / stairs, `encounterId` → battle-dungeon or story stage) | 28 part-91 subchapters. 18 dungeonMaps, 495 dungeon nodes | Subchapter: `UnlockCode.relatedChapterText` (Hell's Chicken, The 2nd Walpurgis Night…) or `StageChapterText` ("Intervallo III – Miracle in District 20"). Dungeon: `DungeonName_Event` (11), `DungeonNode<chapter>[dungeonId].stageList[]` title/desc (18 dungeons), `DungeonArea` (113 area labels). Walpurgis = part-91 subs whose UnlockCode name contains "Walpurgis": 2nd, 3rd, 4th, 5th, 6th, 8th, 10th (3–4 nodes each) |
| Mirror Dungeon | `mirrordungeon` (only **id 8 = MD8 "Mirror of Sisyphe"** is present, as 4 typeIndex rows: 0 Normal 5F, 1 Hard 5F, 2 Infinity 10F, 3 Extreme 15F; `basicEnemyLevelPerFloor`) → theme pack `mirrordungeon-theme-floor` (128) → `exceptionConditions[{dungeonIdx, selectableFloors}]` gives the floors where a pack can appear per difficulty → `mapGenOption` pools (battlePool / abBattlePool / hardBattlePool / hardAbBattlePool / bossPool) → battle-mirrordungeon stage | 6,159 MD stages. 2,591 referenced by current packs, **3,568 unreferenced** (older seasons) | Pack: `MirrorDungeonTheme[id].name` 128/128 in en/kr/jp. Season: `MirrorDungeonName` `mirrordungeon_name_<1-8>[_<diff>]` (names for all 8 seasons, structure only for MD8). Pack `uiConfigs.showBossIds` names the boss units shown on the pack card |
| Railway | `railway-dungeon` line (8 rows: 1, 2, 3, 4, 5, 6, 1001, 1002) → `sector[]` node (`nodeId`, `stageId`, `nextNodes`, `isBossNode`, `isStartOfOneCycle`…) → battle-railway-dungeon stage | 70 nodes, 65 stages | Line: `RailwayDungeon[id].name` ("Line 1"…). Station: `RailwayDungeonStationName[line].nameList[node]`. Node: `RailwayDungeonNode*` title/desc. **The key scheme is irregular**: line 1 uses "1".."13", lines 2–6 use `<line><node:02>` ("201"), 1001 uses "1001<nn>" / "1<nn>", 1002 uses "1002<nn>". Lines 1–4 are past `endDate` (2023–25). 1001/1002 are the BokGak reruns (`uiConfig.isBokgak`) |
| Reflectrial | `boss-raid` (4) → `difficulties[]` (NORMAL/HARD) → `stageId` → battle-bossraid (8 stages, 1 wave each). `uiConfigs.mainUnitId`, `phases[]` | 4 raids × 2 | `BossRaidUI` `boss_raid_<id>_boss_title` / `_banner_title`. Examples: 10001 "Rufo, Docent of The Ring's School of Fauvism", 10002 "Ricardo, Big Brother of the Middle", 10003 "Flash Phenomenon – Im Gyeong-eop", 10004 "Lei Heng" |
| Schemacraft | `schema-craft` (1, `finalBossList`) → `schema-craft-enemy-set` (182) by `floor` 1–6 and id `F<floor><N/E/B><nn>` → enemies / refill / summons | 182 sets | **No localized set names.** `label` and `enemies[].name` are Korean dev strings (e.g. F1N01 "불한당"). Use unit names from Enemies loc. Every set carries `mapName`, `bgm` and **`sourceStageId`** (182/182 resolve: 96 MD, 85 story, 1 dungeon), the stage the set was cloned from. That makes "where this fight originally appears" a data link |
| Luxcavation | EXP: `exp-dungeon` (18, `groupid`, `validAttacks` SLASH/PENETRATE/HIT, `daysofweek`) → battle-exp-dungeon. Thread: `thread-dungeon` (7 slots, `abnormalityId`) → `selectStage[]` (`ui_id`, `abnormalityId`, `stageId`, unlock node) → battle-thread-dungeon (35) | 18 + 35 | Thread: `ThreadDungeon[ui_id].name` (21 names, e.g. 2 "Headless Ichthys", 12 "Brazen Bull – Tearful"). EXP has no names, only attack type and level group. The encounter reader currently ignores both structure tables (context is only "EXP" / "Thread") |

### 1b. Name coverage (measured)

- Story/event node titles (`StageNode`, 43 files, 516 ids; jp has 517). Of the 616 unique nodes: matched by nodeId
  501, by stageId 27, by `nodeInfoId` 61, **no title 27**. STORY nodes are mostly unnamed; 25 of the 27 are NORMAL.
  Lookup order: nodeId → nodeInfoId → stageId. Example 10208 → "Slot Machines", place "Casino 1F".
- Chapter text: 27 of 39 unique subchapters have `StageChapterText`. The 12 without are the 8 HARD reruns,
  9113/9117/9123/9129 (Walpurgis, named via UnlockCode) and 9123/9129 with `region` None.
- MD packs 128/128. Railway lines 8/8. Raids 4/4. Thread names 21/21. Schemacraft and EXP: no names.

### 1c. What a stage entry carries (displayable)

Stage top level (battle-story keys, n=453): `stageLevel`, `recommendedLevel`, `stageType` (Normal / Abnormality),
`participantInfo{min,max}`, `turnLimit`, `staminaCost`, `story{enter, exit, others}` (scene ids such as "S602B" that
link to story scenes and backgrounds, see §2b), `stageScriptList` (mechanics hooks such as "Refill",
"BrassBull_Second"), `includeBoss` (9 only), `dangerLevel`, `isBatonPassOn`, `stageContinueInfo`,
`abnormalityEventList`, `battleCameraInfo`. MD stages add `attackType` / `attributeType` (3,316).
Wave (7,589 waves): `unitList` / `subUnitList` / `summonList` / `assistantUnitList` / `supportUnitList` entries with
`unitID`, `unitCount`, `unitLevel` (+`unitSyncLevel` 140, `isHide` 11), `battleMapInfo{mapName, mapSize}` (`mapSize`
on 916 waves: 18–42, a camera/stage width), `bgmList` (192 distinct FMOD event names such as
"Battle_Cp4_Ally_4" / "Battle_Cp4_Enemy_4". Dungeon `uiConfig.mainBGM` uses the full "event:/BGM/…" path),
`enemyPositionID` / `allyPositionID` (formation ids), `battleCameraWaveInfo`.
Waves per stage: story 383×1, 38×2, 26×3, 6×4. Railway goes up to 9 waves.
Example 10602 (Canto VI): Lv25, 6 participants, wave 1 on Cp6_TCorpBackstreet, 2×90114 + 3×90115 Lv25 plus six
refill entries, bgm Battle_Cp4_*_4, story enter S602B.

Stage-node art: `Sprite/StageNodeCG/MainChapter<part>/SubChapter<id>/<nodeId>.png` (316 sprites). 430 of 616 nodes
match by `nodeIllustIdString` / nodeId / stageId.

### 1d. Missing or partial in this install

- **Canto X:** the latest node list has 7 nodes (11001–11007). 11001 is reused by RPG nodes and is in no stage
  table. The battles live in the Canto X RPG layer: `RPGSystem` (19,451 rows) references 35 non-zero `battleId`s.
  Only 14 resolve to battle-story; **21 (11027–11059) are absent**. battle-story holds 11002–11024 and 11043 on
  `Cp10RPG_*` maps. 34 BattleMapPresets are never used by any stage, including
  `Cp10_C_JeannePhase1-3` and `Cp10_C_WardenPhase1-4`. The art for the missing upper/late Canto X fights is shipped,
  but their stage data is not.
- MD: structure exists for season 8 only. The 3,568 unreferenced MD stages (id prefixes 201–205, 207–208: probably
  `20<season>…`, *inferred* and unconfirmed) can only be grouped by id prefix, not by pack or floor.
- Railway lines 1–4 are expired but still complete in the data, so they are browsable as "past".
- The encounter reader's 87 "Unlisted stage" story ids: 21 Canto X RPG battles, 15 `600xx` (probably the
  `battle-story/schema-craft-battle.json` file, unverified), Intervallo extras (9107xx, 9109xx…), and
  20250401 / 20260000 (April Fools, `Fools_*` maps).

## 2. Backgrounds

### 2a. Battle maps (`battleMapInfo.mapName`)

- **They resolve to prefabs** `BattleMapPreset_<mapName>`, container
  `Assets/Resources_moved/Prefab/Battle/BattleMapPresets/BattleMapPreset_<mapName>.prefab`. There are 334 prefabs in
  51 bundles, plus one (`Cp6_BossBattle`) under `Prefab/Battle/Map/`, for 335 in total. Matching is case-insensitive.
- **304 distinct map names** are used (all stage tables plus Schemacraft `mapName`; Schemacraft adds no new names).
  **301 resolve.** 3 do not: `Cp4_AdaptedLobotomy`, `Cp4_AdaptedLobotomy_v1` and `Cp4_AdminOffice` (stages
  10416–10425) exist only as `…_sizeup` presets. Their waves carry `mapSize` 23–33.28. Whether the client maps them to
  `_sizeup` is *not established*. 34 presets are used by no stage (TestRoom, Canto X phases, LCorpElevatorRed/Blue,
  `*_light`, `*_fire`…).
- **Structure** (root MonoBehaviour, identified by typetree keys because the script class can't be resolved):
  `_mapSize`, `_defaultLookPos`, `_backRootTransform` → `BG_Pivot`, `_floorRootTransform` → `Board_Pivot`,
  `_foregroundObjList`, `_defaultMapSprite`, `_timelines`, `_dofRange`, `_vignetteRange`, `_minZoom`,
  `_craterMaterial` / `_craterBaseColor`, `_followAllRot`. `_player/_enemyPositionList` is empty in all 335.
  Hierarchy: `BG_Pivot` (z = 11) / `Background_MasterTransform` (far layers at increasing z), then `Board_Pivot` /
  `BattleGround` (a mesh plus collider: the floor plane), `Floor_MasterTransform`, `Foreground_MasterTransform`
  (pivots at z from +10 to −17) and dark vignette quads (`back_drak_Sharp_*`, `Floor_drak`). **Parallax comes from
  real z-depth under a perspective camera** (`BG_Pivot` z = 11; foreground pivots down to z −17.6), with sortingOrder
  as the tiebreak. It is not scripted scroll.
- **Two build styles:**
  - Sprite style (265 presets; Cp3–Cp7, Ab_, MD maps): SpriteRenderer layers. Example `Cp6_TCorpBackstreet`: 21
    SpriteRenderers, order −9 … +7, plus 1 Animator and 2 ParticleSystems (smoke/particles).
  - Quad style (70 presets with zero SpriteRenderers: Cp8+, Cp9, Cp10, Walpu6/8/10, Intervallo 8.5/9.5): textured
    quads (`MeshRenderer`, material `m_<layer>` with `_MainTex = <layer>`, some with `_Dissolve_Tex` / `_Noise_Tex`
    shader FX) inside `SortingGroup`s. Example `Cp9_CorridorB`.
- Extras across all presets: ParticleSystem in 329, Animator in 216, SortingGroup in 171, **Spine
  SkeletonAnimation in 5** (Cp4_DonglangBattle (+_v1), Cp4_NCorSquareRoom, Cp5_TheDepthsOfHeart (+_Awaken)),
  PlayableDirector timelines in 5 (Cp6.5-2_WarpTrain ×4, Cp6_BossBattle), Light / SkinnedMesh in 3, and 67 empty
  sprite slots.
- **Key finding: 330 of 335 presets carry a ready-made flattened background** in `_defaultMapSprite`, an in-bundle
  Sprite. 324 are 2000×1200, 4 are 2048×1229, one is 2001×1200 and one is 1024×614. Examples:
  `Cp6_TCorpBackstreet` → `battle_t_backstreet`, `Cp9_CorridorB` → `battle_corridor_B`, `Ab_TiedKing` →
  `battle_boundking`. I viewed 4 of them (TCorpBackstreet, CorridorB, Cp10 GreatHall, Cp10 BuffetImmature). Each is
  a full composite of the layered scene. Five have none: `Ab_Yinglong`, `Cp9_Thumbfinger` and
  `Cp8.5-1_FinalTest_LastExam` (all three used by stages), plus `Cp3_B2_LCorpS_Light` and `TestRoom`.
  A few default sprites are shared or oddly named, e.g. `Cp10_C_5F_GreatHall` → `battle_adult_buffet`. Ten names
  are shared by two presets each (Fools_ copies and similar).
- Usage: 57 maps appear only in story, 7 only in MD, 4 only in ab, 2 only in railway. Prefix families: Cp4 36,
  Cp5 33, Cp7 32, Ab_ 31 (abnormality-specific arenas, e.g. Ab_TiedKing, Ab_ElectricSheep), Cp8 27, Cp6 26, Cp9 25,
  Cp10RPG 14, Walpu4 8, MD floors (B1Vault / B2Mine / B3_FathomsOfTheEgoEntrance _L/_M/_R, the only presets with
  `_timelines`), Fools_ 4.
- Memory: the full census walk of all 335 presets ran in 31 s at 1.8 GB peak RSS in one process.

### 2b. Story backgrounds (separate from battle maps)

- `Assets/Resources_moved/Story/Backgrounds/<Episode>/<name>.png`: 662 flat sprites (655 distinct names). A
  duplicate set of 475 sits under `Sprite/LoadCgThumbnail/Default/BG/` (loading-screen thumbnails).
- They are referenced by the story scene scripts `Story/Effect/<sceneId>.json` (990 TextAssets, rows
  `{id, bg, bgm, characterlist, cg, voice, effect, …}`). The `bg` values carry modifiers
  (`story_park:mode=FADE_IN:duration=2`), so strip at the first `:`. That leaves **565 distinct backgrounds; all
  resolve**: 555 by sprite name, plus 10 "Bus_*" keys that name a **folder** (`Story/Backgrounds/Bus_evening_R/` holds
  `bus_casino_R` + `far_casino_R`). Bus/ship window backgrounds are two layers (the interior and a scrolling `far_`
  layer), in L and R variants. 111 Story/Backgrounds sprites are referenced by no scene. The most-used key is
  `blackbg` (329 rows).
- **The link chain stage → story → background exists:** `battle-*.story.enter/exit` (388 enter, 269 exit) gives
  scene ids. Example 10602 `S602B` → `bg: story_t_backstreet`, the story-side twin of the battle map
  `battle_t_backstreet`.

## 3. Other surprises

- `StagePartText.part_2 = "Paradiso"` exists with no part-2 data.
- `mirrordungeon-theme-floor.mapGenOption` has a `specialEventPool` (134 refs) that `encounters.MD_POOLS` doesn't
  list. All of its ids, and all eventPool ids, are event encounters (971xxx/901xxx), not battle stages. Every battle-pool
  reference resolves.
- Theme packs also carry `type: STORY` (16) and `RAILWAY` (12), and `difficulty: DIFFICULT` (60, the hard-only
  packs).
- Schemacraft `sourceStageId` is the only explicit "copied from" link in stage data. Railway (`bossUnitIdList`) and
  raid (`mainUnitId`) are the only places besides MD `showBossIds` and Schemacraft `finalBossList` that name a
  boss outright.
- No localized names exist for EXP Luxcavation stages or Schemacraft sets.

## Implementation notes

Can be built with the current architecture:
- **`kinds/encounter.py` (or `stage.py`)**: one entity per browsable container (subchapter / dungeon / MD pack /
  railway line / raid / Schemacraft floor / Luxcavation slot), each holding the ordered nodes → stages → waves and
  unit rows (id, count, level, place), map, bgm, recommended level and stage type. Facets: mode, season or part,
  context, stageType. Reuse `encounters.by_unit`'s per-mode walkers. Refactor them to yield `(mode, container,
  node, stage)` and keep `by_unit` as a projection of that. Fixes needed on the way: merge split `part` copies by
  (sub, node); key stages by (table, id); carry maps forward across waves; skip sync chapters; name HARD reruns via
  `mapIllustId`; read exp-dungeon / thread-dungeon / railway sector structure; resolve titles nodeId → nodeInfoId
  → stageId.
- Unit rows link to existing enemy / abnormality entities by unit id, so the browser is mostly cross-links. Story
  enter/exit scene ids can link to the story kind and its backgrounds.
- **`kinds/background.py`**: battle maps keyed by preset. Preview and export use `_defaultMapSprite`, which is
  already flattened, for 330/335 presets, through the existing Sprite save path. Export the layer sprites/textures as
  a "parts" content group, the same convention as story standing models. Story backgrounds are plain sprites
  grouped by episode folder; Bus_* folders export as two layers. Map ↔ stage cross-reference comes from the
  encounter rows.
- Stage-node CG thumbnails (316) and MD/railway names make good list art and labels.

Out of scope, or needing new subsystems:
- A live layered render of maps: perspective-camera parallax by z, quad materials with dissolve/noise shaders,
  particle systems (329 presets), Animator FX, 5 Spine maps and 5 PlayableDirector timelines. This is full Unity
  scene rendering. The flattened default sprite makes it unnecessary for previews. Only the 5 presets without one
  (3 of them used) would show "layers only".
- MD floor-by-floor map generation (`mapGenSequence`, random pools and probabilities), railway rotation logic,
  `stageScriptList` mechanics, `enemyPositionID` formations and `mapSize` camera behaviour. Show these as data;
  interpreting them is combat or run simulation.
- BGM playback from `bgmList` needs FMOD event → bank/clip resolution, which belongs to the audio survey. The names
  are FMOD event paths, not clip names.
- Canto X's missing 21 stages, and MD seasons 1–7 pack structure: not in the install, so the browser can only show
  them as unlisted or id-grouped.
