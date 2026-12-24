# Game data notes

Limbus Company's files don't always say what they mean, and sometimes say something else. This page records
those mismatches and oddities, measured against the install indexed on 2026-12-19/20; counts follow the game. It's
for anyone reading limbex's code ("why does it do that?") and anyone extracting from this game with other tools.
How limbex builds on them lives elsewhere: [enemies.md](enemies.md) (the enemy model),
[animation-pipeline.md](animation-pipeline.md), [export-formats.md](export-formats.md).

## Enemies

The game has no single enemy taxonomy. Four independent questions get conflated, in the data and on the wikis
alike:

| Question | Values | Where it comes from |
|---|---|---|
| **Where does it appear?** (mode, overlapping) | Story (Cantos, story Abnormality fights, Intervallo and event dungeons), Mirror Dungeon, Refraction Railway, Reflectrial, Schemacraft, Luxcavation (EXP / Thread) | which stage table lists it |
| **What is it?** (entity class) | Abnormality, Distortion, E.G.O Corrosion / Effloresced E.G.O, Peccatulum, human (Fixer, Syndicate, Finger…), Shadow, support character, mechanism unit | lore; Observation Logs; keywords; tables |
| **How is it fought?** (format) | Regular encounter (Dashboard chain) or Focused encounter (manual targeting, Core and Parts) | stage type; the unit's table |
| **What role does it play there?** | regular, focused, elite, boss, final boss | the encounter, per mode |

### Where enemies appear

Every mode has its own stage table; a stage is waves of `unitList` (plus `subUnitList` reinforcements). 1,707
enemy units appear in at least one; 446 appear in more than one mode, so modes are tags, not folders.

| Mode (game term) | Data | Structure | Roles the game names |
|---|---|---|---|
| Story: Cantos | `battle-story` (453 stages), `battle-ab` (172 Abnormality fights) | chapter → stage | Canto finales are "Proelium Fatale" |
| Story: Intervallos and events | `battle-dungeon` (153), `dungeonMap` | dungeon map nodes | node types `battle`, `ab_battle`, `hard_battle`, `boss`, `event`, `save` |
| Mirror Dungeon 거울 던전 | `battle-mirrordungeon` (6,159), `mirrordungeon-theme-floor` (128 theme packs) | version → floor → theme pack → node | Regular 일반 전투, Focused 집중 전투, Elite 정예 전투, Abnormality 환상체 전투, Boss 보스 전투; per pack: `battlePool`, `abBattlePool`, `hardBattlePool`, `hardAbBattlePool`, `bossPool` |
| Refraction Railway 굴절철도 | `battle-railway-dungeon` (65), `railway-dungeon` (8 lines) | line → station → wave | boss nodes (`isBossNode`, `bossUnitIdList`) |
| Reflectrial | `battle-bossraid` (8), `boss-raid` (4 raids, Normal / Hard) | raid → difficulty → phase | a main unit per raid (`mainUnitId`, keyword `BOSS_RAID_MAIN_UNIT`) |
| Schemacraft | `schema-craft-enemy-set` (182 sets), `schema-craft` | floor 1–6 → set | normal / Elite 정예 / boss / Final Boss 최종 보스 (Cleaners, Ricardo, Alley, Black Cloud, Le Ruse) |
| Luxcavation | `battle-exp-dungeon` (18), `battle-thread-dungeon` (35) | EXP: human factions; Thread: Abnormalities | — |

Internal names differ from the game's: Reflectrial is the "boss raid" system (`boss-raid`, `BossRaidUI`, and its own
localization writes it `Reflectrial][lairtcelfeR`); Schemacraft is `schema-craft` in data and `Limtochess` in its UI
text; the department-store RPG mode is `RPGSystem`.

### What the files say

- **Stage type `Abnormality` means a focused fight**, not an Abnormality: Mirror Dungeon has 2,293 such stages,
  Reflectrial and the Railway use nothing else, and many feature human bosses.
- **`static-data/abnormality-unit` is the focused-fight unit table**, not a list of Abnormalities: 1,345 units
  with `abnormalityPartList`, `patternID`, `phaseIDList`. It holds real Abnormalities, and also Ricardo, Ahab, the
  Thumb and Ring Fingers, butlers and Pequod villagers.
  - `isOriginNormalEnemy` (302 units): a regular enemy rebuilt as a focused fight.
  - `overridePersonalityId` (171): an identity used as an enemy.
  - keyword `SHADOW_ENEMY` (171): Shadow versions.
  - `classType` (the ZAYIN…ALEPH risk level) is set on 1,187 of them, humans included; 20 spell it `ZYAIN`.
- **`static-data/enemy`** (655 units) is the regular-encounter table. Only 8 have a `classType`.
- **Support characters are their own table**, `static-data/assistant` (22 units, localization "Assist" 어시스트):
  Jia Xichun, Lin Daiyu, Vespa, Moses, Ezra, A Certain Sinclair, Aeng-du, Bamboo-hatted Kim, Kira, Pwie, a Magical
  Girl, each with a separate "Body" unit. Some story allies are in the focused table instead ("Kkomi and
  Vergilius?").
- **Mechanism units**: 92 units only ever appear hidden in waves (`isHide`), e.g. the Corpse Palanquin's elders,
  the Corpus Theater, the Flash Phenomenon projector, unnamed parts. Bosses with hearts or separate parts use them.
- **The Observation Logs** (localization `AbnormalityGuides`, 196 entries, keyed by unit id) are the closest thing
  to a codex: Abnormalities, Distortions and Effloresced E.G.O users, plus a few humans (Kromer, Dongbaek). Code names
  start with a source letter (F, T, O, M, L); `TE` marks E.G.O corrosions, lowercase suffixes mark sub-entities;
  Distortions use other code forms (e.g. `IR-14-42`); some entries are `????????`.
- **Schemacraft's set ids carry the role, its `kind` field doesn't**: `F1N01` normal, `F1E01` elite, `F1B01` boss
  (`AB-` labels mark Abnormality sets, "(정예판)" an elite version), while only one set has `kind: elite`.
- **Boss music looks like a tier and isn't.** `Battle_Cp5_MiddleBossBattle` exists for Cantos 5 and 6 only; the
  other Cantos use `Battle_Cp<n>_Boss_<k>`. The game's own text never says 중간보스 (mid-boss); that tier is
  community usage (see [enemies.md](enemies.md#community-claims)).

### Peculiar details (measured 2026-12-20)

**Motion slots aren't skill numbers.** A skill's `skillMotion` names the slot it plays (S1, S5, Default…), and
limbex labels enemy actions with the names of the skills that play them (Skills_Abnormality localization), as for
identities:

- Of 2,032 enemy skills, 616 play a slot of another number. Brazen Bull's third skill, "Charge In", plays S5, and
  its fourth plays S3.
- 421 slots are played by two or more skills, so the label joins them ("Heated Cries / Heated Screams"). Usually
  these are different units wearing the same prefab, or a boss's phases.
- 112 skills are performed in the resting pose (`skillMotion: Default`), with no attack animation of their own.
  They're kept in `data.pose_skills` and don't rename the idle action.
- Some prefabs keep skill timelines that none of their units play: Headless Ichthys S2, Don Quixote S11, Ahab S4
  and S6–S9. The game never shows a name for them, and limbex labels them "S4 (no skill uses it)".
- Non-skill slots (Default, Move, Damaged, Guard, Evade, Dead, Parrying) have no skill names in game either.

**One name, several prefabs.** 25 enemy names are worn by more than one prefab, each with its own units and modes:
Bongy ×4 (normal, seasoning, soy, elite), Headless Ichthys ×3, Sancho ×2, the three Gondolas. Headless Ichthys's
`8031` prefab fights in Luxcavation (Thread), the Mirror Dungeon and Railway Line 1; `8537` in the Mirror Dungeon
and Railway; `1411` only in the Mirror Dungeon's "Bloodtinged Ichthyic Odor" pack.

**Modes say where it fights now, not where it debuted.** The static data has no "first appearance" field. Stage
tables describe the current game, rotated-out Mirror Dungeon packs and Railway lines survive only as unlisted
stages, and unit-id ranges aren't a documented chronology. So limbex doesn't claim a debut (a card shows its first
mode with "+N"). The one origin link the data has is Schemacraft's `sourceStageId`.

**Question marks do three jobs.** Of 29 enemy names ending in "?":

- **11 are variants of an existing name**, numbered by question marks: "분노 죄종", "분노 죄종?", "분노 죄종??"
  (Peccatulum Irae, Irae?, Irae??). namu.wiki calls the Peccatula "1–3형". That ordering is likely but not stated
  anywhere, so the survey rows aren't matched to the "?" names.
- **Characters not yet revealed** where they fight: "Heathcliff?", "Kkomi and Vergilius?", "Mad Researcher of the
  Ring?".
- **Literal questions** in the name itself: "Become Strong? Genuinely?".

"???" is a fully hidden name, and is worn by three prefabs.

**Errors in the game's own data:**

- `8105_AhabAppearancece`: Ahab's phase chain (units 81052, 81902, 85792) names a prefab with a doubled suffix,
  which doesn't exist, so that phase links nothing.
- `1297_DistortedMayorsAppearance`: units 1297 and 1303 name it, but the prefab is `1297_DistortedMeyersAppearance`.
  limbex doesn't guess at misspellings.
- `1450_Distorted_ChoiAppearance2p` puts the phase after "Appearance"; it exists, and the phase chain links it.
- `400003_QueenOfHatred` (a support unit) has no "Appearance" in its prefab name. limbex catalogues any prefab a
  unit names exactly.
- `8375B_Barber_Vamp_RoseAppearance`: the prefab is `8375B_barber_vamp_RoseAppearance`. A difference only in letter
  case is matched; a different spelling (`8374_Septempeccata_Iron` vs the `…Iron2` prefab) isn't.
- 13 unit appearances name no prefab in this install: the Abyssal Cult mobs, the Village Chief, five Sea Monster
  mobs, Saint's Hand (성도의 손, which is why its namu claim attached to nothing), plus the misspellings above. One,
  the Last Knight's, sits outside any addressable container.

**Mixed representations in one boss.** Jeanne's third phase mixes Spine motions (`isSpineAnim` 1) with frame
objects; sprite sizes vary inside one prefab (25, 50 and 100 pixels per unit); prefabs reuse another copy's part
ids (`1411_WaterFish` draws the parts of `8031`).

### Phases in the data

- **Phase chains cross characters** (`phaseIDList`): Pequod crew → Queequeg; K Corp Grade 3 → Grade 3 Fury; Le Rouge
  SPA employee → Highdomestic → Buffet (Immature); Ch'unokkun mobs → N Corp photographers; Erlking Heathcliff Main2 →
  Ride.
- **One prefab, two groups:** Mirror Dungeon Ahab's phases 2–3 wear the regular Awaken prefab.
- **Phases known by name only** (no `phaseIDList`): Don Quixote's second phase (hidden beside the first in its
  stage), the Pinky Nursefather's, Yinglong's 2p / 3p.
- **The Middle Nursefather** keeps phases 1–3 as clip sets inside one prefab (`MiddleFinger_father_Phase1_*`…); its
  `Phase4` prefab sits in no catalogue container and no unit wears it.
- **No motion slot names a transition.** Phase changes are FX objects inside a phase's prefab
  (`FX_Mon_Cp3_Cromer_Change`, Le Rouge's `PhaseChange`, `SKL4_Change`).
- **Body parts:** 252 prefabs are multipart, but only 45 carry renderer or slot maps (`partsViewInfo`,
  `part_spineInfo`, which exists even where Spine is off); the other 207 are hit zones on one body.

## Encounters and stages

- **Stage ids repeat across tables.** 85 ids are both a `battle-story` and a `battle-ab` stage (a node plays both),
  so a stage is identified by (table, id).
- **`part` lists nodes several times:** 2,394 node rows, 616 unique (subchapter, node). Canto X appears twice (9128
  is a sync copy).
- **A wave without a map keeps the previous one.** `battleMapInfo.mapName` is only set when it changes.
- **Node titles are keyed three ways.** `StageNode` matches 501 of 616 nodes by node id, 61 by `nodeInfoId`, 27 by
  stage id; 27 have no title at all (mostly plain story nodes).
- **Walpurgis Nights have no type**; only their `UnlockCode` name says "Walpurgis".
- **Mirror Dungeon: structure for season 8 only.** All eight seasons have names, but only MD8 has floors and packs.
  3,568 of 6,159 MD stages belong to no current pack and can only be grouped by id prefix.
- **Twelve Mirror Dungeon packs are named after Railway lines** ("Line 1 : MADNESS", "Line 6 - Recollection").
- **Railway node keys follow no single scheme:** line 1 uses "1".."13", lines 2–6 `<line><node:02>`, 1001 both
  "1001<nn>" and "1<nn>", 1002 "1002<nn>". Lines 1–4 are expired but complete.
- **Schemacraft sets have no localized names** (labels are Korean dev strings), but every set has `sourceStageId`,
  the stage it was cloned from (96 MD, 85 story, 1 dungeon).
- **Missing stages.** 21 Canto X battles the RPG layer references (11027–11059) aren't in any stage table, and 34
  battle maps no stage uses include Jeanne's and the Warden's phases: the art ships, the stage data doesn't. 36
  enemies appear in no stage (support units, which players choose; those Canto X bosses; prefabs no unit wears).
- **Battle maps are pre-flattened.** `BattleMapPreset_<map>._defaultMapSprite` is a 2000×1200 composite of the layers
  (330 of 335 presets carry one). Stages use 304 map names, 301 of which resolve.
- **Story backgrounds are separate:** 662 flat sprites named by the scene scripts' `bg` (all 565 names used
  resolve), plus 70 multi-layer entries in `ScenarioMapCode`. Stages reach them through `story.enter` / `story.exit`.
- **Mirror Dungeon pools reach beyond battles:** `specialEventPool` and `eventPool` ids are event encounters
  (971xxx / 901xxx), not stages. Theme packs also carry `type: STORY` / `RAILWAY` and `difficulty: DIFFICULT`.
- **Bosses are named outright in few places:** Railway `bossUnitIdList`, raid `mainUnitId`, MD `showBossIds`,
  Schemacraft `finalBossList`. EXP Luxcavation stages and Schemacraft sets have no localized names.

## Retired content (the Arknights collaboration)

"Pilgrimage of Compassion" (선의의 순례, subchapters 9120 normal / 9121 hard, stages 912001–912114, event code
`pilgrimage`, season 8000) ended in 2025. Measured 2026-12-21 against the install and the local download cache,
plus an older Addressables catalog left in LocalLow (`catalog_S1.json`, build s20260521):

- **The game removes the switch, not the content.** The rows that opened the event (`event`, `main-event`, gacha)
  are gone; the 20 `static-data/<table>/<table>-pilgrimage.json` files, every unit, all 28 stages and 38
  localization files per language survive, including the complete story dialogue (PC01A–PC14I) in EN/KR/JP. Nothing
  in the data says the event is over except that nothing reachable points at it any more.
- **Assets go in stages.** Story standing art for every collab speaker (Amiya, Kal'tsit, Skadi, Irene…) was already
  gone in May 2026; between May and December 88 more keys disappeared (7 SD prefabs, 25 skill icons, 28 stage
  images, 19 theatre images, event banners). Battle maps (7 `BattleMapPreset_Cp8.5-2_*`), cutscene prefabs, the
  Amiya announcer (sprite and 55 voice clips), cosmetics and most event UI remain, and limbex lists them in
  Backgrounds, Resources, Audio and Encounters; the four collab E.G.O are in E.G.O.
- **Removed prefabs survive as dependencies.** `1288_LastKnight_Appearance` and the distorted Mayors have no key of
  their own any more; they sit inside the cutscene prefabs `ProduceObject_1288` / `ProduceObject_Mayors` as child
  objects, not prefabs. limbex lists the 123 in-battle cutscene prefabs as Story cutscenes and names, on them, the units
  whose appearance survives only there (three in this install, all from the collaboration); the stages those units
  fight in point at the cutscene, never at an Enemies rig. The Mayors object is named `1297_DistortedMeyersAppearance` while the units name
  `…Mayors…`, so even a name lookup misses it.
- **Dangling references are left in place.** 19 of the 23 collab units name an `appearance` that matches no object,
  stage nodes still name their removed illustrations, story speakers have no model code (Mon3tr) or no art. The
  game never follows them because nothing reachable uses them.
- **The cache keeps one version per bundle,** so the only history on disk is an old catalog file someone's install
  happened to leave behind; without it, class "referenced but removed" can't be told from "never shipped".

## Game updates (the 2026-12-17 patch, measured 2026-12-24)

- **An update lands in two places:** Steam rewrites install files (50 here, 2.7 GB: the game code, 38 data bundles,
  two localization files, one sound bank) and the game downloads new bundle versions into its cache on next launch
  (676 files, 0.65 GB, over three days of play). The cache keeps one version per bundle: old ones are deleted.
- **Content can arrive before its text.** The patch added a Reflectrial boss raid (2 stages, 3 enemies, a phase-2
  cutscene) with names, but six status-effect and three skill icons (`DrunkTeacher`, `VulnerableShieldChun`) have
  no text in any localization file, shipped or listed; limbex shows their keys.
- **`RemoteLocalizeFileList.json` lists 1,292 localization files by category;** 21 of them aren't in the install
  (older releases' skills, passives and items). Nothing in LocalLow holds text: it's logs, notices and the
  Addressables catalog.
- limbex picked the patch up incrementally (65 bundles re-read, 8 categories rebuilt, 38 s) with a catalog
  identical, row for row, to a fresh build of the patched install.

## Releases in file names

- **A release names its files.** Static data ships as `static-data/<table>/<table>-<code>.json`: `enemy-pilgrimage`,
  `battle-story/storybattle-pilgrimage-normal`, `buff-enemy-a1c5p1`. A code shared by files of three or more tables is
  a release (an event, a Walpurgis Night `walpu6` / `wp4`, a Canto part `a1c7p2`, a Mirror Dungeon season `mirror6`, a
  Railway line `refraction3`); numbers and one-table suffixes (`mirrordungeon-battle5-0`) only split a table. limbex's
  Event facet is built from this (61 releases on 2026-12-21), named by the chapters of the stages each release adds.
- **Not every table can tell you.** The `part` table (chapters and subchapters) sits whole in its newest file
  (`part-a1c9p3`), so a subchapter's release comes from its stages, not from its part row.
- **Nothing marks a release ended.** Its switch rows disappear (event, main-event, gacha) and its data stays; a
  release that "isn't in the schedule" is indistinguishable from one the schedule simply doesn't list.
- **An older Addressables catalog shows more churn than removals.** Comparing this install with a May 2026 catalog
  left in LocalLow, keys vanish for current content too (story-theater images under `SubChapter106/`): files get
  renamed and repacked, so a missing key alone isn't evidence of removed content. `tools/event_report.py` lists them
  as "removed or renamed".

## Story dialogue

- **Dialogue outlives its story's other assets.** 999 stories have text in `Localize/<lang>/StoryData`. The story
  theater places 667 (chapter, subchapter, order, node, Before / After), identity stories 188; 14 are reachable only
  through a stage's `story` field (the collaboration's PC01A…, after its theater entries went); 130 nothing names
  (in-battle interludes `…I`, Canto X RPG scenes, six collaboration `PC…B`). limbex places those by their id family
  (`PC02B` with `PC01A`), marked inferred, or lists them unplaced.
- **A line's speaker is a model code** (often a Korean name, `아미야`), named through ScenarioModelCodes; story
  characters (the standing art) carry the same codes, which is how a speaker without art shows.
- **Voices hang off a separate script:** `Story/Effect/<story>.json` names a clip per line; a story without it has no
  voice in the install, whatever its text says.

## Story and NPCs

- **NPC folder ids look like npcKeys and mostly aren't** (51 agree, 95 don't; BenchKid's folder number is the
  Warden's key). Names join through `RPGSystem.prefabKey` instead.
- **EN localization ships placeholders**: Korean dev labels and "???" as display names (19 NPCs).
- **`RPGSystem` is a mixed bag** (NPC, spawn, dialogue, quest and pattern records in one list), and repeats records:
  72 swarm-mob rows are 45 mobs. Their `visualFrameCount` matches the sheet slices exactly (206/206), so swarm
  animations are fully data-timed.
- **The story asset tables are empty.** `scenario-asset` and `skill-motion` have no rows; the real character map is
  the TextAsset `ScenarioModelCodeAddressable`.
- **Standing models are flat layers:** a `default` body, `face_*` patches, and a visible 20×20 `pivot` marker with
  the top sorting order. Drawing every layer puts a square on the forehead and stacks every face. L/R face sets are
  gaze directions, not mirrors.
- **"StorySpine" in a prefab name doesn't mean a skeleton:** 13 of 23 are effect objects; 10 reach a Spine atlas.
- **Scenario scripts are hand-typed:** spaces around ':', typos (`waittme`, `waitime`, `fece_sad`, `ALL-1`), case
  variants. Arknights collab models are referenced but absent (downloaded on demand).

## Audio and UI text

- **Every sound bank is a pair:** `X.bank` holds FMOD event metadata and no audio, `X.assets.bank` one FSB5 with the
  clips. 64,879 clips (63,681 names; a BGM can sit in three banks). Voice and story use FMOD FADPCM, BGM and SFX
  Vorbis. Ten `.assets.bank` files are 494-byte empties.
- **`Master.strings.bank` is the only map of event paths,** and it doesn't match what ships: it names banks that
  aren't in the install (`Temp_*`, several `RPG_CP10_*`) and misses some that are (`CP10-RPG-A`, `S908A`).
- **Loop points are effectively absent:** 6 of 64,879 clips carry loop info, all BGM; FMOD's loop regions live in
  event logic the banks don't expose.
- **Story clip ids name the recording session, not the story** (`E615I` plays `S651V-1157`); the bank is the story.
  The Effect scripts' `voice` field also holds dialogue blips (`D_Normal`, `D_Tick`) that aren't clips.
- **`Voice_Default_*` banks contain SFX too**, and the `1D101A`-style banks are story voice despite the name.
- **UI icons mostly resolve by id:** status effects 1,699 / 1,767, skill icons 3,491 / 3,729, E.G.O gifts 566 / 574;
  item icons mostly don't (8 / 195). The game's fonts are third-party licensed: listed, never exported.

- **A voice line's text id is its clip name** (PersonalityVoiceDlg, EGOVoiceDig [sic], BattleAnnouncerDlg); story
  lines join through `Story/Effect/<story>.json`'s voice field instead.
- **Announcer references slip in letter case;** matched case-insensitively, 61 of 70 announcers get a name, the rest
  have none in the data.
- **Names and subtitles carry rich-text tags** (`<color>`, `<b>`, `<s>`), which have to be stripped for display.

## Identities

- **Uptie art is named `_normal` and `_gacksung`.** `<id>_normal*` is Uptie 1 art, `<id>_gacksung*` ("awakening")
  Uptie 3. Base identities have no `_gacksung`. limbex calls them UT1 / UT3 and exports to `portraits/ut1/`,
  `portraits/ut3/`; when a UT1 card image is missing it falls back to the `_normal_profile` portrait.
- **Seasons don't say when most identities came out.** `season` is 1–8 for seasonal identities, 9101–9110 for
  Walpurgis Nights, 8000 for collaborations, **0 for 78 identities** (the game's "Base") and **missing for 2**.
  limbex places those by their `updatedDate` inside the game's own season windows (`season-info`), records that the
  season was inferred, and offers a "Standard" split for identities the general dispenser sells (vending machine
  0).
- **April Fools identities are filed as season 0.** Ids 400025–400036 (one per sinner); limbex groups them under
  their own "April Fools" season.
- **Sinners are spelled several ways in asset names**: `Ishmeal`, `Ismael`, `Heathclif`, `Merusault`, `Rodya`,
  `Yi_Sang`. limbex matches every known spelling (`limbex/sinners.py`).
- **Several identities share one bundle** (four of Ishmael's), and **partner sprite sheets carry another
  identity's id** (`10707_Heathclif_Queequeg_SDAtlas`). Ownership comes from the prefab's references, and an id in a
  sheet name decides over character names.
- **Skill animation slots aren't skill numbers.** A skill's `skillMotion` names its motion slot, and it is set only
  on the skill's first level entry; later levels inherit it. Slots 7–16 are S1–S10, 24–26 S11–S13, 17 parrying,
  37 duel win, and so on (`limbex/animset.py`).
- **Second forms are separate prefabs the main prefab never references**: `<main stem>_<Form>Appearance`
  (`_Ride`, `_Awaken`, …). limbex finds them by that rule.

## E.G.O

- **Card art is `<id>_cg` (awakening) and `<id>_e_cg` (corrosion).**
- **A skill can play another skill's view.** `skillData[].actionScript` redirects; early E.G.O are shifted by one
  (skill 2010111 plays `SkillViewEGO_2010121`). The corroded unit is a separate prefab,
  `ErosionAppearance_<corrosion skill id>`.
- **Battle cinematics are separate E.G.O entries with six-digit ids** (201011, 203011, 205011, 206011, 211011):
  stripped variants of their parent, with no Abnormality. limbex folds them under the parent, keeping their ids.
- **The Abnormality an E.G.O comes from** is in its skills' localization (`abName`). Base E.G.O carry the sinner's
  name there instead.
- **Every view has `promotion_Before` / `promotion_After` groups** driving the battle background. limbex labels
  them Threadspin below / from III. That's inferred from the game's symbol names and the wiki, not confirmed.

## Animation data

- **Clip names repeat.** Every E.G.O view has clips called `Recorded`, `Recorded (1)`…; limbex identifies clips by
  path id.
- **Muted tracks still play.** Index Nursefather Yi Sang's second form is authored entirely muted in S3 and the game
  unmutes it in code. limbex keeps muted branches, marked "(muted)".
- **Group names are the only hint of meaning**, and they're inconsistent: numeric (`0`/`1`/`2`), paired
  (`Normal`/`Upgrade`, `buff`/`nonebuff`, `KnockBack_true`/`false`), per-unit (`UnitID_10316`), conditions
  (`isErode`, `cartridge`, `Realisation`), folders (`front`, `back`, `DoNotAdj`, `Fx_preivew` [sic]). See the branch
  rules in [animation-pipeline.md](animation-pipeline.md#branches-which-groups-play-together).
- **Some branches carry only markers** (no clips): a knockback ending differs in its move and stun events.
- **Characters joining another unit's skill** have their timelines in a separate `CharacterAppearanceFollowProfile`,
  sometimes with a different copy of a timeline of the same name.

## Spine

- **Skeletons and atlases are paired by reference, not by name.** In 149 cases the names differ (a skeleton called
  `skeleton` with `04_seven_ryoshu.atlas`). limbex renames skeletons after their atlas.
- **One character can be several stacked skeletons** (Ahab's back hair). limbex combines same-space layers.
- **Converter pitfalls:** an empty default skin shifts skin indices in spine-cpp 4.2; negative-scale mixes on
  world-transform constraints behave differently in 4.0 and 4.2. See [spine.md](spine.md).

## Localization and keys

- **Keyword and association names have prefixes**: `UnitKeyword_<KEY>`, `associationName_<KEY>`, season titles
  `season_title_<n>`. A missing translation should show the bare key, not the prefixed one.
- **Retired keywords are struck through** (`<s>…</s>`) in the text; limbex marks them "(legacy)".
- **"Refracted"** in an enemy name marks Refraction Railway variants of existing enemies.

## Files

- **TextAssets have no reliable extension.** An atlas or a skeleton is recognized by content.
- **Some names differ only in case** (`ahab_ism.png` / `Ahab_ism.png`), which collide on Windows; limbex renames
  one with its siblings and atlas pages.
- **Download-cache bundles carry no Unity version**; it's read from the install's `globalgamemanagers`.
