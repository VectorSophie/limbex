# Game data notes

Limbus Company's files don't always say what they mean, and sometimes say something else. This page records the
conventions and oddities limbex has to handle, what it does about each, and where the evidence is. Everything here
was checked against the game version indexed on 2026-12-19; counts follow the game. It's meant for anyone reading
the code ("why does it do that?") and for anyone extracting from this game with other tools.

Each entry: **what the data says**, *what it means*, and what limbex does.

## Enemies

The game has no single enemy taxonomy, and the community fills the gaps with its own terms. Four independent
questions get conflated, in the data and on the wikis alike:

| Question | Values | Where it comes from |
|---|---|---|
| **Where does it appear?** (mode, overlapping) | Story (Cantos, story Abnormality fights, Intervallo and event dungeons), Mirror Dungeon, Refraction Railway, Reflectrial, Schemacraft, Luxcavation (EXP / Thread) | which stage table lists it |
| **What is it?** (entity class) | Abnormality, Distortion, E.G.O Corrosion / Effloresced E.G.O, Peccatulum, human (Fixer, Syndicate, Finger…), Shadow, support character, mechanism unit | lore; Observation Logs; keywords; tables |
| **How is it fought?** (format) | Regular encounter (Dashboard chain) or Focused encounter (manual targeting, Core and Parts) | stage type; the unit's table |
| **What role does it play there?** | regular, focused, elite, boss, final boss; "mid-boss" in community usage | the encounter, per mode |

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
- **"Mid-boss" (중간보스) is a community term.** The game's text uses 정예 (elite), 보스 (boss) and 최종 보스 (final
  boss, Schemacraft and Section 3 of some battles) but never 중간보스. Players and namu.wiki use it for named bosses
  partway through a story chapter (Starbuck, for example; namu.wiki couldn't be read automatically, so this follows
  the maintainer's account). limbex will treat it as a curated role.
- **"Underboss" and "Capo" are ranks**: keywords like `THUMB_LEVEL_MIDDLE_CAPO_UNDERBOSS` describe the Thumb's
  hierarchy. "The Middle" is a Syndicate.
- **A reference that resolves to nothing:** one unit's `appearance` is `8105_AhabAppearancece`; the only prefab is
  `8105_AhabAppearance`.

### What limbex does

Since 0.4 (in development) there is one Enemies catalogue: every appearance prefab the regular, focused and support
unit tables name (500 on 2026-12-19), browsed by:

| Facet | Values (measured) | Source |
|---|---|---|
| Appears in | Mirror Dungeon 412, Story 397, Schemacraft 194, Railway 128, Luxcavation 98, Reflectrial 17, in no stage 40 | stage tables, overlapping |
| Class | human 279, Abnormality / Distortion 85, unclassified 81, support 17, Peccatulum 14, mechanism 14, Effloresced E.G.O 11 | Observation Logs, support table, hidden-only units, keywords |
| Encounter | focused 384, regular 236, support 17 | which unit table |
| Association, risk level, sin, trait | as the units say | unit data |

**Roles from namu.wiki.** The game's data marks boss nodes per mode but has no mid-boss tier, so the Role facet is
curated: a survey of namu.wiki (2026-12-19, 451 entries from its chapter mid-boss and final-boss navboxes, the
Railway final-boss navbox and the battle pages) was matched to units by in-game Korean name with
`tools/curate_enemy_roles.py` into `limbex/curated/enemy_roles.json`: 426 entries matched 678 units, giving final boss
40, mid-boss 48, boss 57 and regular 68 appearances; its 지원 and 기믹 entries feed the Support and Mechanism classes.
Unmatched: names the survey built that the game doesn't use (the 죄종 "1–3형" headings), and two K Corp. checkpoint
agents absent from the game files. Where namu disagrees with itself (르누아르 브랜드 매니저: mid-boss in the navbox,
final boss on its battle page; 취수야객: mid-boss in Canto 8, final boss in 8.5) the higher tier is kept with the note.
namu also uses tiers limbex doesn't model yet: 히든 보스, 필수 보스, 층 보스, 이벤트 보스, 개그성 보스, 하위 개체, 소환수.

Still open: roles per encounter from the game's own data (Mirror Dungeon floor bosses, Railway boss nodes, Reflectrial main units,
Schemacraft boss and final-boss sets); the 79 unclassified units
(monster bosses outside the Observation Logs such as the Roach Emperor or Headless Ichthys, event units, Moby Dick's
heart); identities used as enemies and Shadows, which name no appearance of their own (they borrow the identity's
prefab) and so aren't listed yet.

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
- **Trailing `?` / `??`** in an enemy name ("Peccatulum Irae?", "Peccatulum Pigritiae??") marks variants of the same enemy
  shown under a not-yet-identified name; they're separate units.

## Files

- **TextAssets have no reliable extension.** An atlas or a skeleton is recognized by content.
- **Some names differ only in case** (`ahab_ism.png` / `Ahab_ism.png`), which collide on Windows; limbex renames
  one with its siblings and atlas pages.
- **Download-cache bundles carry no Unity version**; it's read from the install's `globalgamemanagers`.
