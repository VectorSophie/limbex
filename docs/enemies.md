# How limbex models enemies

The game mixes several questions about an enemy (where it fights, what it is, how it's fought, what role it plays);
[game-data-notes.md](game-data-notes.md#enemies) records what the files actually say. This page is how limbex turns
that into one Enemies catalogue: every appearance prefab the regular, focused and support unit tables name, plus 96
Shadow entries that point at an identity, with later phases merged into their boss (576 entries on 2026-12-19).

## Enemy data model

Each question is its own axis. Each axis records where its answer comes from: **game** (the install's static data
and localization) or **curated** (limbex's own tables, including the community survey). Facets carry this as
`source`, and the frontend shows curated and inferred values dimmer.

| Axis (facet) | Question | Values (measured 2026-12-19) | Source |
|---|---|---|---|
| Appears in (`mode`) | Where does it fight? Modes overlap. | Mirror Dungeon 485, Story 382, Railway 206, Schemacraft 198, Luxcavation 98, Walpurgis Night 22, Reflectrial 15, Event 2, in no stage 36 | game: stage tables |
| Class (`class`) | What is it? | human 285, Peccatulum 110 (96 of them Shadows), identity / Shadow 96, unknown 85, Abnormality / Distortion 83, Effloresced E.G.O 11, Ordeal 8 | game: Observation Logs, keywords, associations, prefab names (Ordeal) |
| Function (`function`) | What is it for? | support 17, mechanism 13 (game) + 6 (curated) | game: the support table; units that are only ever hidden. curated: namu's 지원 / 기믹 |
| Role (`role`) | What does the game make it in a fight? | in a boss fight 147, boss 143, elite 75 (stated) + 98 (inferred), final boss 7 | game: encounter data; inferred: Mirror Dungeon hard pools |
| Tier (`tier`) | What does the community call it? | regular 68, boss 56, mid-boss 45, final boss 36 | curated: namu.wiki survey |
| Encounter (`format`) | How is it fought? | focused 459, regular 278 | game: stageType / unit table |
| Association, risk, sin, trait | | | game: unit data |

**Unclassified.** Nothing in the data says what 85 entries are: the Roach Emperor, Muga Ryōshū and Erlking
Heathcliff are Distortions by the story, not by any field; event mobs, trash crabs, gnomes, jar monsters, and
prefabs no unit wears (`8366_Test`…) stay **Unknown**. Companions show their group.

## Encounters carry roles

`limbex/encounters.py` reads every mode's stage data into one row per (unit, stage, place):

- `mode` and `context`: a readable place (Canto V, Intervallo 6.5, The 2nd Walpurgis Night, a theme pack's name,
  Line 3, Raid 10003 (Hard), Floor 5, EXP);
- `stage`, `table` (stage ids repeat across tables) and `format`;
- `role`: the encounter's tier;
- `place`: main, reinforcement (`subUnitList`), backup (`supportUnitList`: enemy units held to enter later), summon,
  support (`assistantUnitList`), hidden, or reserve (a hidden copy of a unit that also stands visible: a refill);
- `featured`: whether the data names this unit as the fight's boss (True / False), or None where the mode names nobody;
- `bgm`: any boss music the stage plays (kept as evidence, never turned into a tier);
- `basis`: "game" where the data states the role, "inferred" where limbex reads it from unlabelled structure.

The same unit can be a boss in one row and ordinary in another, and nothing is collapsed. An entity keeps its rows
under `data.encounters`. The Role facet counts a value only for the named boss, for a unit on the field of a boss
fight that names nobody (`boss_fight`), or for an elite. The Encounters tab lists the same rows by stage.

| Mode | Where roles come from |
|---|---|
| Story, Intervallos, events | `part` lists every chapter's stage nodes. A stage with `includeBoss` is a boss fight, but nothing names its boss. Intervallo and event dungeons (`dungeonMap`) mark `boss`, `hard_battle` and `hard_ab_battle` nodes. Chapter 91 entries ending ".5" are Intervallos, names with "Walpurgis" are Walpurgis Nights, the rest are events. |
| Mirror Dungeon | Each theme pack's `mapGenOption` pools: `bossPool` is boss; `hardBattlePool` and `hardAbBattlePool` are elite (inferred: the UI lists 일반 / 집중 / 정예 / 환상체 / 보스 and the pools aren't labelled). `uiConfigs.showBossIds` names the featured bosses. |
| Railway | `isBossNode` sectors and the line's `bossUnitIdList`, which also names the featured units. |
| Reflectrial | Every raid is a boss fight. Each difficulty's `uiConfigs.mainUnitId` is the featured unit. |
| Schemacraft | The set id `F<floor><N\|E\|B><nn>` gives regular / elite / boss. `schema-craft.finalBossList[].enemySetId` names the final-boss sets; a set's `label` names its featured units; `summons` are summons. Other letters (C, R, A, K) carry no role. |
| Luxcavation | No roles. |
| Any mode | Stages no current theme pack, line or raid references still count for their mode, as "Unlisted stage", with no role. |

Still open: naming the actual boss in story stages, which the data doesn't do.

## Community claims

The game has no mid-boss tier, so the Tier facet comes from a namu.wiki survey (2026-12-19, 451 rows from its
chapter mid-boss / final-boss navboxes, the Railway final-boss navbox and the battle pages).
`tools/curate_enemy_roles.py <survey.json> <game> <catalog>` turns it into `limbex/curated/enemy_roles.json`:

- **One claim per survey row:** role, where, note, source URL and designations (히든 보스 hidden_boss, 층 보스
  floor_boss, 이벤트 보스 event_boss, 필수 / 선택 보스, 소환 summon, 기믹 mechanism, 페이즈 phase). Nothing is merged
  across rows: 취수야객 is a mid-boss in Canto 8 and a final boss in 8.5, and keeps both claims.
- **Matching by in-game Korean name**, in order: exact, ignoring punctuation, split "A / B" headings, a unique titled
  name, three names settled by hand.
- **No blind merges.** A name that hits several units goes only to those whose game encounters fall in the modes the
  claim names. Everything else is reported in [enemy-roles-report.md](enemy-roles-report.md).
- **Claims never decide which assets exist.** They only add a Tier value, curated functions and `data.community`
  on entities the game data already lists.

On the 2026-12-19 survey: 426 of 451 rows matched; claims went to 566 units; 25 rows matched nothing (mostly the
죄종 "1–3형" headings the survey made up, plus two K Corp. agents absent from the files).

## Shadows

171 units have `overridePersonalityId` and no appearance of their own; all are `SHADOW_ENEMY` and named
"(Refracted) Peccatulum Invidiae". limbex lists them once per identity (96 entries, key `<identity id>_Shadow`,
named "Peccatulum Invidiae · <identity title>"). `data.ref` points at the identity; preview, thumbnail, export plan,
finish and folder forward to the identity kind, so their files are the identity's own, written once. Their
encounters, classes and roles are their own. Export content choices translate: battle sprites → poses + SD Spine,
animations → animations, particles → particles.

## Phases and forms

An enemy's appearance prefabs are grouped by evidence in the data (`limbex/kinds/_forms.py`). Each prefab stays its
own exportable asset; grouping only says how they relate. 72 groups on 2026-12-19.

| Relation | Evidence | Count | In the app |
|---|---|---|---|
| phase | the unit's `phaseIDList` lists the later-phase unit, whose prefab differs; or a phase suffix on the same stem (`_2p`, `2p`, `_Phase4`) | 22 | merged into the base entry; the phase / form picker |
| transformation | `_Awaken` / `_Erosion` on a base's stem | 5 | its own entry, linked both ways; also a form in the base's picker |
| mode copy | `_Mirror` (a Mirror Dungeon build) | 3 | as transformation |
| version | `_v<n>` | | as transformation |
| actor / summon / mechanism | the name extends the base's stem, or shares its appearance id, **and** its units fight in the same stages | 27 / 0 / 5 | its own entry, linked; exported with the boss on request (Companion units) |
| component | a shared appearance id with no shared stage (spawned by script, such as `8106_MobiDick_Heart`) | 15 | linked, role left open |
| skill-only phases | `phaseIDList` units that all wear the same prefab | 5 entries | counted ("3 phases on this model"), not a form |
| reserve copy | a hidden copy of a unit that also stands visible | | encounter place `reserve`, not a mechanism |

A name alone never links two prefabs unless it states the relation (a phase or form suffix). Phase prefabs whose
units' names differ keep their own names (the Warden's third phase is "The Chaplain").

Preview, frame-object motions, part states and phase-change effects are covered in
[animation-pipeline.md](animation-pipeline.md); the export layout and manifest fields (`members`, `member_of`,
`ref`, `encounters`, `parts`, `skill_phases`) in [export-formats.md](export-formats.md#enemies-npcs). Exporting a
boss exports its base prefab plus every phase and form in its own folder (`Phase2_8410/`, `Awaken_8106/`), and
companions under `companions/` when selected. Separate prefabs (a boss and its companions) carry no placement
relative to each other, so they're never composed.
