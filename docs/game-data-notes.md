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
stages, and unit-id ranges aren't a documented chronology. So limbex doesn't claim a debut. The card caption shows
the first mode alphabetically with "+N" for the others; the section grouping places a card in every mode.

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
  which doesn't exist.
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

**Mirror Dungeon packs named after Railway lines.** Twelve theme packs are called "Line 1", "Line 1 : MADNESS",
"Line 6 - Recollection" and so on, mirroring the Railway. An encounter's mode tells them apart from Railway lines of
the same name.

**Mixed representations in one boss.** Jeanne's third phase mixes Spine motions (`isSpineAnim` 1) with frame
objects; sprite sizes vary inside one prefab (25, 50 and 100 pixels per unit); prefabs reuse another copy's part
ids (`1411_WaterFish` draws the parts of `8031`).

### What limbex does

Since 0.4 (in development) there is one Enemies catalogue: every appearance prefab the regular, focused and support
unit tables name, plus 96 Shadow entries that point at an identity: 575 entries on 2026-12-19, later phases merged into their boss. It follows the data model below.

### Enemy data model

The game mixes up several questions about an enemy, so limbex keeps each on its own axis. Each axis records where its
answer comes from: **game** (the install's static data and localization) or **curated** (limbex's own tables,
including the community survey). Facets carry this as `source`, and the frontend can show it.

| Axis (facet) | Question | Values (measured 2026-12-19) | Source |
|---|---|---|---|
| Appears in (`mode`) | Where does it fight? Modes overlap. | Mirror Dungeon 485, Story 382, Railway 206, Schemacraft 198, Luxcavation 98, Walpurgis Night 22, Reflectrial 15, Event 2, in no stage 36 | game: stage tables (below) |
| Class (`class`) | What is it? | human 285, Peccatulum 110 (96 of them Shadows), identity / Shadow 96, unknown 85, Abnormality / Distortion 83, Effloresced E.G.O 11, Ordeal 8 | game: Observation Logs, keywords, associations, prefab names (Ordeal) |
| Function (`function`) | What is it for? | support 17, mechanism 13 (game) + 6 (curated) | game: the support table; units that are only ever hidden. curated: namu's 지원 / 기믹 |
| Role (`role`) | What does the game make it in a fight? | in a boss fight 147, boss 143, elite 75 (stated) + 98 (inferred), final boss 7 | game: encounter data (below); inferred: Mirror Dungeon hard pools |
| Tier (`tier`) | What does the community call it? | regular 68, boss 56, mid-boss 45, final boss 36 | curated: namu.wiki survey |
| Encounter (`format`) | How is it fought? | focused 459, regular 278 | game: stageType / unit table |
| Association, risk, sin, trait | | | game: unit data |

**Encounters, not units, carry roles.** `limbex/encounters.py` reads every mode's stage data into one row per (unit,
stage, place) with these fields:

- `mode` and `context`: a readable place (Canto V, Intervallo 6.5, The 2nd Walpurgis Night, a theme pack's name, Line 3,
  Raid 10003 (Hard), Floor 5, EXP);
- `stage` and `format`;
- `role`: the encounter's tier;
- `place`: main, reinforcement (`subUnitList`), backup (`supportUnitList`: enemy units held to enter later), summon,
  support (`assistantUnitList`), hidden, or reserve (a hidden copy of a unit that also stands visible: a refill);
- `featured`: whether the data names this unit as the fight's boss (True / False), or None where the mode names nobody;
- `bgm`: any boss music the stage plays;
- `basis`: "game" where the data states the role, "inferred" where limbex reads it from unlabelled structure (Mirror
  Dungeon hard pools as elite). The Role facet then carries source "inferred" and shows dimmer, like curated values.

The same unit can be a boss in one row and ordinary in another, and nothing is collapsed. An entity keeps its rows
grouped under `data.encounters`. The Role facet summarises them: a value counts only for the named boss, for a unit on
the field of a boss fight that names nobody (`boss_fight`), or for an elite.

| Mode | Where roles come from |
|---|---|
| Story, Intervallos, events | `part` lists every chapter's stage nodes. A stage with `includeBoss` is a boss fight, but nothing names its boss. Intervallo and event dungeons (`dungeonMap`) mark `boss`, `hard_battle` and `hard_ab_battle` nodes. Chapters come from UnlockCode text: chapter 91 entries ending ".5" are Intervallos, names with "Walpurgis" are Walpurgis Nights, and the rest are events. Stage ids repeat across `battle-story` and `battle-ab` (85 of them): a node plays both. |
| Mirror Dungeon | Each theme pack's `mapGenOption` pools decide the role: `bossPool` is boss; `hardBattlePool` and `hardAbBattlePool` are elite (inferred: the UI lists 일반 / 집중 / 정예 / 환상체 / 보스 and the pools aren't labelled). `uiConfigs.showBossIds` names the featured bosses; some packs name a whole group. |
| Railway | `isBossNode` sectors and the line's `bossUnitIdList`, which also names the featured units. |
| Reflectrial | Every raid is a boss fight. Each difficulty's `uiConfigs.mainUnitId` is the featured unit. |
| Schemacraft | The enemy set id `F<floor><N\|E\|B><nn>` gives regular / elite / boss; the set's own `kind` field is unreliable. `schema-craft.finalBossList[].enemySetId` names the final-boss sets. A set's `label` names its featured units, and `summons` are summons. Sets with other letters (C, R, A, K) carry no role. |
| Luxcavation | `battle-exp-dungeon` / `battle-thread-dungeon`: no roles. |
| Any mode | Stages no current theme pack, line or raid references (rotated-out content) still count for their mode, as "Unlisted stage", with no role. |

**Not in any stage (36).** The 17 support units never appear in waves, because players choose them. The Canto 10
lower-part bosses (the Warden, Jeanne and her blueprints, Buffet (Perfect)) appear in no stage table this install
holds; their stages presumably arrive with the server data. The rest are prefabs no unit wears.

**Boss music is evidence, not a tier.** Stage waves name their BGM, and names like `Battle_Cp5_MiddleBossBattle` look
like a mid-boss label. They aren't a system: "MiddleBoss" exists for Cantos 5 and 6 only, and the other Cantos use
`Battle_Cp<n>_Boss_<k>`. limbex keeps them on encounter rows as `bgm` and derives nothing from them.

**Community claims are supplementary.** The game's data has no mid-boss tier, so the Tier facet comes from a namu.wiki
survey (2026-12-19, 451 rows from its chapter mid-boss / final-boss navboxes, the Railway final-boss navbox and the
battle pages). `tools/curate_enemy_roles.py <survey.json> <game> <catalog>` turns it into
`limbex/curated/enemy_roles.json`:

- **One claim per survey row:** its role, where, note, source URL and designations (히든 보스 hidden_boss, 층 보스
  floor_boss, 이벤트 보스 event_boss, 필수 / 선택 보스, 소환 summon, 기믹 mechanism, 페이즈 phase), read from the note
  and place. Nothing is merged across rows: 취수야객 is a mid-boss in Canto 8 and a final boss in 8.5, and keeps both
  claims.
- **Matching by in-game Korean name**, in order: exact, ignoring punctuation, split "A / B" headings, a unique titled
  name, three names settled by hand.
- **No blind merges.** A name that hits several units goes only to those whose game encounters fall in the modes the
  claim names. A unique name is trusted. Everything else is reported.
- **The report:** `docs/enemy-roles-report.md` lists every unmatched row, the claims attached to no unit and the
  claims narrowed by mode.
- **Claims never decide which assets exist.** They only add a Tier facet value, curated functions, and
  `data.community` on entities the game data already lists.

On the 2026-12-19 survey: 426 of 451 rows matched; claims went to 566 units; 25 rows matched nothing (mostly the 죄종
"1–3형" headings the survey made up, plus two K Corp. agents absent from the files). 5 rows were attached to none: support
units have no stage to tell copies apart, and 간수 and 성도의 손 never appear in a stage wave.

**Shadows and Peccatula Invidiae reference their identity.** 171 units have `overridePersonalityId` and no appearance
of their own. All of them are `SHADOW_ENEMY`, and the game names every one "(Refracted) Peccatulum Invidiae". So the
identity-wearing enemies, the Shadows and the Peccatula Invidiae are one group. limbex lists them once per identity
(96 entries, key `<identity id>_Shadow`, named "Peccatulum Invidiae · <identity title>").

- `data.ref` points at the identity.
- Preview, thumbnail, export plan, finish and the export folder all forward to the identity kind. Their files are the
  identity's own, read and written once, never copied into Enemies.
- Their encounters, classes and roles are their own.

### Phases and forms

An enemy's appearance prefabs are grouped by evidence in the data (`limbex/kinds/_forms.py`). Each prefab stays its
own exportable asset; grouping only says how they relate. On the 2026-12-19 install there are 72 groups.

| Relation | Evidence | Count | In the app |
|---|---|---|---|
| phase | the unit's `phaseIDList` lists the later-phase unit, whose prefab differs (primary); or a phase suffix on the same stem (`_2p`, `2p`, `_Phase4`) | 22 | merged into the base entry; the phase / form picker |
| transformation | `_Awaken` / `_Erosion` on a base's stem | 5 | its own entry, linked both ways; also a form in the base's picker |
| mode copy | `_Mirror` (a Mirror Dungeon build) | 3 | as transformation |
| version | `_v<n>` (an alternate build of the same prefab) | | as transformation |
| actor / summon / mechanism | the name extends the base's stem, or shares its appearance id, **and** its units fight in the same stages; the relation is their place there (summoned, only hidden, or otherwise beside the boss) | 27 / 0 / 5 | its own entry, linked; exported with the boss on request (Companion units) |
| component | a shared appearance id with no shared stage (spawned by script, such as `8106_MobiDick_Heart`) | 15 | linked, role left open |
| skill-only phases | `phaseIDList` units that all wear the same prefab | 5 entries | counted ("3 phases on this model"), not a form |
| reserve copy | a hidden copy of a unit that also stands visible in the stage | | encounter place `reserve`, not a mechanism |

A name alone never links two prefabs unless the name itself states the relation (a phase or form suffix). Phase
prefabs whose units' names differ keep their own names (the Warden's third phase is "The Chaplain").

**Preview.** Phases and forms are AnimationSet sources. The shared preview builds each one, and the phase / form
picker chooses between them. Each phase names its clips after its own prefab (`RealDon_1p_Default`,
`RealDon_2p_Default`), so for Enemies the game's motion suffix (Default, Move, Damaged, Evade, Guard, Dead, Parrying,
S1…, Special…) is the action the picker switches. There is no boss-specific renderer.

**Frame-object motions (found by the audit).** 41 entries, Kromer's second phase among them, don't animate through
AnimationClips. Their `motionList` entries (`isSpineAnim: 0`) point at `motionObjects`: GameObjects holding one
SpriteRenderer per frame, layer and part, named `<motion>_f<frame>_l<layer>_p<part>_<n|d|nd>` (normal / destroyed).
The preview doesn't decode these yet, so such a phase isn't offered in the picker and is listed as "frame-object
motions, not previewed yet". The export writes their sprites. This is the main open item before 0.4.0. Examples:
Nothing There, the Knight of Despair, Brazen Bull, Headless Ichthys, the Ebony Queen's Apple, Golden Apple, the Elk
Sheep and the Tied King (whose only clips are a shared steam-machine effect).

**Body parts.** `abnormalityPartList` → `abnormality-part` gives each part's type and flags (destroyable, sprite change
on destruction, vanish). The prefab's `partsViewInfo` lists, per part id, the renderer objects that draw it whole and
destroyed: the frame objects above (`idle_f1_l4_p2_n` / `…_d`). Its `part_spineInfo` slot lists exist even where
Spine is off. 252 multipart prefabs:

- 45 carry renderer or slot maps;
- 207 have parts with no separate visuals (hit zones on one body).

The inspector lists each prefab's parts, and the export writes a `parts.json` beside each multipart prefab with the
static data and the renderer and slot maps. Isolating a part in the preview will follow the frame-object motions.

**Combined rendering.** Where a prefab holds its parts as children, the preview already draws them together. Separate
prefabs (a boss and its companions) carry no placement relative to each other in the data, so they're never composed.

**Transitions.** Only what the assets hold. The preview lists phase-change / transformation effect objects found in a
phase's prefab:

- `FX_Mon_Cp3_Cromer_Change` in Kromer's second phase;
- `PhaseChange`, `PhaseChange2` in Le Rouge Highdomestic;
- `Fx_Char_Transform` / `_Reverse` on the Index disciple;
- `SKL4_Change`.

These are FX overlays the preview doesn't draw, and they're exported with their prefab. No motion slot names a
transition.

**Export.**

- **Complete boss:** exporting a boss exports its base prefab plus every phase and form, each in its own folder
  (`Phase2_8410/`, `Awaken_8106/`). Companions go under `companions/` when "Companion units" is selected.
- **Selected phase:** the animation export picks the selected phase.
- **One component:** every component that is its own entry can be exported alone.
- **Manifest:** each item records `members` (appearance, relation, phase or form, label, container, units, evidence,
  folder), `member_of`, `ref`, `encounters` (mode, context, role, place, featured, basis), `parts` and `skill_phases`.

**Shadows' content choices** are translated into the identity's: battle sprites → poses + SD Spine, animations →
animations, particles → particles. Portraits, skill icons and illustration Spine aren't part of the enemy.

**Structural exceptions found in the roster survey (2026-12-19):**

- **Phase chains that cross characters,** from the data's `phaseIDList`:
  - Pequod crew → Queequeg;
  - K Corp Grade 3 → Grade 3 Fury;
  - Le Rouge SPA employee → Highdomestic → Buffet (Immature);
  - Ch'unokkun mobs → N Corp photographers;
  - Maggotapple p1 → p2;
  - Erlking Heathcliff Main2 → Ride.
- **One prefab, two groups:** Mirror Dungeon Ahab's phases 2–3 wear the regular Awaken prefab. That prefab stays its
  own entry, with both links in `member_of`.
- **A typo in the game data:** Ahab's `phaseIDList` second unit (81052) names the appearance `8105_AhabAppearancece`,
  which doesn't exist, so it links nothing.
- **Phases known by name only** (no `phaseIDList`): Don Quixote's second phase (hidden beside the first in its
  stage), the Pinky Nursefather's, Yinglong's 2p / 3p.
- **Phases with frame-object motions** (exported, not previewed yet): Jeanne phase 3, Maggotapple, Kromer phase 2,
  Papa Bongy (both builds), Yinglong phase 2. 10 groups have no previewable clip at all.
- **The Middle Nursefather** keeps phases 1–3 as clip sets inside one prefab (`MiddleFinger_father_Phase1_*`…). Its
  `Phase4` prefab sits in no catalogue container, and no unit wears it.

**Unclassified.** Of the 91 entries without a class, the 8 Ordeal monsters get the Ordeal class from the game's prefab
names (`Ordeal_Dawn_Green…`). Companions show their group. The rest stay **Unknown**, because nothing in the data says
what they are (85 entries): the Roach Emperor, Muga Ryōshū and Erlking Heathcliff are Distortions by the story, not by any field;
event mobs, trash crabs, gnomes, jar monsters, and prefabs no unit wears (`8366_Test`…).

Still open: naming the actual boss in story stages, which the data doesn't do.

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
