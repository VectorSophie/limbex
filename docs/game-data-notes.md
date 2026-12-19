# Game data notes

Limbus Company's files don't always say what they mean, and sometimes say something else. This page records the
conventions and oddities limbex has to handle, what it does about each, and where the evidence is. Everything here
was checked against the game version indexed on 2026-12-19; counts follow the game. It's meant for anyone reading
the code ("why does it do that?") and for anyone extracting from this game with other tools.

Each entry: **what the data says**, *what it means*, and what limbex does.

## Enemies: three questions the data mixes up

The game has no single enemy taxonomy. Three independent things get conflated, in the data and on the wiki alike:

| Question | Values | Where it comes from |
|---|---|---|
| **What is it?** (entity class) | Abnormality, Distortion, E.G.O Corrosion / Effloresced E.G.O, Peccatulum, human (Fixer, Syndicate, Finger…), Shadow | lore; the Observation Logs; keywords |
| **How is it fought?** (encounter format) | Regular encounter (Dashboard chain) or Focused encounter (manual targeting, Core and Parts) | which static-data table defines the unit |
| **What role does it play here?** (encounter role) | normal, hard ("risky"), focused, boss, elite, final boss | the *encounter* in each game mode, not the unit |

### What the files say

- **`static-data/abnormality-unit` is not a list of Abnormalities.** It's the table of units fought in the Focused
  (part-based) format: 1,345 units with `abnormalityPartList`, `patternID`, `phaseIDList`. It holds real
  Abnormalities, and also Ricardo, Ahab, the Thumb and Ring Fingers, butlers and Pequod villagers.
  - `isOriginNormalEnemy` (302 units): a regular enemy rebuilt as a focused fight.
  - `overridePersonalityId` (171): an identity used as an enemy.
  - keyword `SHADOW_ENEMY` (171): Shadow versions.
  - `classType` (the ZAYIN…ALEPH risk level) is set on 1,187 of them, humans included; 20 spell it `ZYAIN`.
- **`static-data/enemy`** (655 units) is the regular-encounter table. Only 8 have a `classType`.
- **The Observation Logs** (localization `AbnormalityGuides`, 196 entries, keyed by `abnormality-unit` id) are the
  closest thing to a codex. They list Abnormalities, Distortions and Effloresced E.G.O users, plus a few humans
  (Kromer, Dongbaek). Code names start with a source letter (F, T, O, M, L); `TE` marks E.G.O corrosions,
  lowercase suffixes mark sub-entities; Distortions use a different code form (e.g. `IR-14-42`), and some entries
  are `????????`.
- **Boss tiers live on encounters, per mode:**
  - story dungeons (`dungeonMap.encounter`): `battle`, `ab_battle`, `hard_battle`, `boss`, `event`, `save`;
  - Mirror Dungeon (`encounterType`): `BATTLE`, `AB_BATTLE`, `HARD_BATTLE`, `HARD_AB_BATTLE`, `BOSS`,
    `HIDDEN_BATTLE`, with per-floor `bossPool`s by theme pack;
  - Refraction Railway: `isBossNode`, `bossUnitIdList`;
  - Schemacraft: `ELITE` stages, `bossStage`, `finalBossList` (Cleaners, Ricardo, Alley, Black Cloud, Le Ruse);
  - events: `ELITE`, `SECTION_BOSS`, `FINAL_BOSS`;
  - boss raids: keyword `BOSS_RAID_MAIN_UNIT`.
  The same unit can be a regular fight in one mode and a boss in another. The story UI marks Canto finales
  "Proelium Fatale".
- **"Underboss" and "Capo" are ranks, not tiers**: keywords like `THUMB_LEVEL_MIDDLE_CAPO_UNDERBOSS` describe the
  Thumb's hierarchy. "The Middle" is a Syndicate. Neither the data nor the English wiki has a "mid-boss" or
  "mini-boss" tier.
- **A reference that resolves to nothing:** one unit's `appearance` is `8105_AhabAppearancece`; the only prefab is
  `8105_AhabAppearance`.

### What limbex does now, and next

The 0.3 Enemies and Abnormalities tabs follow the two tables, so the Abnormalities tab is really "focused-format
units". Of its 385 appearances, measured:

| What they are | Appearances | Example |
|---|---|---|
| in the Observation Logs (Abnormality, Distortion, Effloresced E.G.O) | 111 | Skin Prophet, Peccatulum Gulae, Effloresced E.G.O::GasHarpoon |
| regular enemies rebuilt as focused fights | 86 | Pequod villagers, refracted butlers |
| human bosses (faction keywords) | 66 | Ricardo, Ahab, the Thumb apprentice, the Ring Nursefather |
| unclear from data alone | 135 | parts and phases (Moby Dick's heart), Starbuck, Vergilius, event units |

Planned for 0.4: browse by the three questions separately. One Enemies catalogue with an entity-class facet
(Abnormality / Distortion / Corrosion / Peccatulum / human faction / Shadow, from the Observation Logs, keywords and
curated labels), a format facet (regular / focused), and roles per encounter shown on the encounter, not baked into
the unit. Unclear units stay browsable under their internal names until curated.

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
