# v0.5 survey: NPC localization, assembled story sprites, UI resources, extras

Read-only survey of game build in /data/jackb/limbus-game/game + catalog ~/.cache/limbex-test/catalog.sqlite.
Scripts: (survey scratch) scripts/ (env.py, npc_names.py, scen_survey.py,
model_join.py, psb_dump.py, psb_survey.py, psb_assemble.py, feeling_check.py). Intermediate data next to this file
(npc_names.json, scen_all.json, psb_models.json, ScenarioModelCodeAddressable.json, ScenarioMapCode.json,
assembled test renders *.png — scratch only, nothing in the repo).

Catalog caveat: it indexes GameObject/Sprite/Texture2D/AnimationClip/TextAsset/SpriteAtlas/Font only — **no
MonoBehaviour, no AudioClip**. The things below were found without MonoBehaviours.

---------------------------------------------------------------------------------------------------------------
## 1. NPC localization

### Tables
| What | Source | Key | Size |
|---|---|---|---|
| RPG NPC names | `Localize/{en,kr,jp}/RPGSystem/*_rpg-loc-npc-*.json` (45 files + route/warden variants) | `key` = npcKey (`N101005`), field `displayName` | 472 keys, 470 in all 3 langs |
| RPG swarm mobs | `RPGSystem/*_rpg-loc-swarm-mob-*.json` (14) | `key` = mobKey, `displayName` | 45 |
| RPG playable chars | `RPGSystem/*_rpg-loc-player-route-{a,b,c}.json` | `key` = playerId ("1".."12"…) | |
| NPC → prefab | static `RPGSystem` table (19451 mixed records), records with `npcKey` | `npcKey`, `prefabKey` ("NPC_Leneant_TypeC.prefab") | 2439 npc records, 619 carry prefabKey, 163 distinct prefabs |
| player → prefab | static `RPGSystem`, records with `playerId` | `playerId`, `prefabKey` ("Player_Yisang_Variant", no .prefab), `portraitKey` ("DP_YiSang") | 59 |
| Story characters | `StaticData/static-data/scenario-asset/ScenarioModelCodeAddressable.json` (TextAsset) **and** loc `*_ScenarioModelCodes-AutoCreated.json` | Korean model code (`"이상"`, `"기사싱클2"`) | 758 each, same keys |
| Battle enemies | `Enemies*.json` (already used by the enemy kind) | | |
| Sinners | `Characters.json` (13), `IntroduceCharacter.json` (12, with bios) | | |

`ScenarioModelCodeAddressable` already embeds kr/jp/en names + nicknames (`krname`, `jpname`, `enname`,
`nickName`, `jpNickName`, `enNickName`); the loc `ScenarioModelCodes-AutoCreated` has the identical EN set
(513 non-empty EN names in both, 0 disagreements).

### Join for current NPC entities (191 from limbex/kinds/npc.py)
**The folder number is NOT the npcKey.** `101005_Newbie_A`-style ids agree with an npcKey of the same prefab only
51 times; 95 disagree (e.g. folder `204001_Alriune` → npcKey `N104029`; `9882` is shared by LeatherMutt and 13 player
variants; `999999` by SuperGuard and both BenchKids). Using the folder id gives wrong names (BenchKid → "The Warden").

Correct join: entity key (prefab name) == `prefabKey` minus `.prefab` → npcKey(s) → `rpg-loc-npc` displayName;
player prefabs: `prefabKey` → playerId → `rpg-loc-player` displayName.

Result over 191 entities:
- **153 (80%) get real EN/KR/JP names**, e.g. `Enemy_NeedleLeatherMutt` → N101034 → "Pincushion Glove" / "바늘꽂이 장갑" /
  "針刺しの手袋"; `NPC_1484_ImmatureBuffet` → N102047 → "The Crimson God [Inchoate Life]" / "붉은 신[미생]" / "赤き神[未生]";
  `Player_Yisang_Variant` → playerId 1 → "Yi Sang".
- **19 resolve to placeholders** (dev labels left untranslated or spoiler masks): '???' (NPC_Alriune, NPC_DemianMom,
  NPC_LaNoirShoeNpcC), Korean in the EN file ('단테 SD', '이스마엘 SD', '로쟈 SD', '3층 오브젝트 1..6', '바깥 중앙 오브젝트',
  '쌓인 것 (연출용 대역)' = "stand-in for cutscene", '부츠 뷔페-화장실', '수셰프의 팔 거래'). Treat as unnamed (fallback to folder name),
  detectable with a Hangul-in-EN / all-'?' check.
- **19 have no name at all**: 5 `NPC_Overhead_*` (UI markers, not characters), `NPC_Invisible`, `NPC_Food1-3`
  (npcKey N105055-57 has no loc entry), `NPC_MerusaultMom` / `NPC_PlaygroundChildA/B` (N107002_C2… present in
  `floor-7-c2` with empty displayName), `Player_Dante2`, `Player_Merusault_C` and a few other player variants with no
  playerId record.
- **Aliases**: 20+ prefabs are reused by several npcKeys with different names (NPC_GoldenHideShine 5 names,
  Enemy_Shopper_B 4: "Anxious Kaki"…, NPC_Faust 3). Pick the most frequent non-placeholder name, keep the rest as aliases
  (searchable).

Story characters (not prefabs): 758 codes, 513 with an EN name in the table; a further **199 of the 245 unnamed codes are
named per line** by the `teller` field of `Localize/*/StoryData/*_<storyId>.json` (e.g. 아야 → "Aya", 홉킨스 → "Hopkins",
눈이붉은자 → "Man with Red Eyes"). ~712/758 nameable. Tellers vary for the same code (T사대표: "Assistant" 108×,
"Employee?" 16×; 파우스트: "Naive Faust?" 9×) → use the most common, ignore "???".

---------------------------------------------------------------------------------------------------------------
## 2. Assembled story sprites

### Structure (all 382 standing models surveyed)
`Story/StandingModel/[<episode>/]<Name>.psb` is a Unity PSD-Importer prefab, **not** a skinned rig:
- root GameObject `<Name>` → flat children (depth 1 in 382/382), one SpriteRenderer each.
- Every child has a local position (Unity units), sortingOrder, sortingLayer 0. **0 non-unit scales, 0 rotations,
  no extra components** (no MonoBehaviour, no bones).
- Sprites: all PPU 100, pivot (0.5,0.5), packed in one Texture2D per psb (e.g. Sinclair_knight2 2048×2048).
- Layer roles: `default` = body with neutral face baked in (381/382; `Nodong` only has `pivot`); `face_*` = full face
  patches all at the same position; `pivot` = **20×20 px head-anchor marker with the highest sortingOrder** (367/382) —
  it must be skipped or it draws on top. Non-standard names: 'fece_sad' (typo), 'close', 'idle2', 'smoke', 'headset'.
- All children are active and enabled in the prefab: the game toggles faces at runtime; data shows no "default face".
- 28 models have `face_*_L` / `face_*_R` pairs (YiSang, Ishmael…). Checked visually: not mirrors — **gaze direction**
  (eyes look left/right). Which one the game picks automatically isn't in data (code: StandingImage.cs /
  StoryStandingPosition.cs per il2cpp metadata strings); 204 scenario lines force it explicitly (`idle_R`, `angry_L`…).

`Story/StandingSprite/*.png` (350) are single flat images (e.g. Dante — clock head, no faces).

### How scripts select pose/expression
Scenario scripts are TextAssets `Story/Effect/<storyId>.json` (990), `{"dataList":[{id, characterlist, feeling, …}]}`.
Text is in `Localize/<lang>/StoryData/<LANG>_<storyId>.json` joined by `id` (`model` = speaker code, `teller`,
`title`, `place`, `content`).
- `characterlist`: `"code:slot[,code:slot…]"`, slot 1-9 (5 = centre), `-1` = remove, `ALL:-1` clears,
  optional `:mode=FADE_IN|FADE_OUT`. Free-form spacing ("단테 : 5") and typos occur ('ALL-1', 'surprise').
- `feeling`: 203 distinct values (idle 3126×, smile 2577×, angry 2022×…) → layer `face_<feeling>`.
- `emotion`: speech-bubble icon (Exclame, Question, Sweat…, 15 values) — separate overlay, not a psb layer.
- `story-auto-change-model` (static, 44 rules): by storyId prefix swap codes (단테→단테2/단테3, 히스클리프→히스클리프2,
  료슈→료슈9장이후담배 "after-Ch9 smoking"), with `excludeStoryIds`.
- code → art: `ScenarioModelCodeAddressable.fileName` → psb (394 codes) or StandingSprite (317), 21 empty
  (narration/"독백"), 26 missing in this install (Arknights collab `Amiya_AK`, `Skadi_AK`, `Kaltsit_AK`; `Rodion_SD`,
  `Blade_A`, K Corp researchers…). Only 3 psbs are never referenced (1FSPA_Noir, Ahab_EGO, T_grade3).
- Per-code presentation: `staringSide` (''/left/right/middle), `bottomYPos` (425 codes), `scale` (243),
  `headPosX/Y`, `psbHeadPosX/Y`, `nameTagColor`, `portraitSpritePath` (→ `Story/StoryPortrait`, 624 resolve),
  `bloodDust` / `autoGlitch` (47 codes: runtime shader effects with face-centre params), `cropForLog`.

Validation of feeling → layer, applied to the speaking code (22 240 feeling lines): exact `face_<f>` 13 010, via
`_L/_R` 7 825, missing 1 236 (almost all `idle` on models without a `face_idle` layer, e.g. Dongrang → means "default
as is"), speaker not a psb 75, no speaker 73. **~94% resolve to a real layer, the rest to the default body.**

### Worked example (S725B line 106)
- Script `Story/Effect/S725B.json`: `{"id":106,"characterlist":"기사싱클2:9:mode=FADE_IN","feeling":"angry", …}`
- Text `en/StoryData/EN_S725B.json`: `{"id":106,"model":"기사싱클2","content":"Mm..."}`
- `ScenarioModelCodeAddressable["기사싱클2"]`: enname "Sinclair", enNickName "The Knight of the White Moon",
  fileName **Sinclair_knight2**, bottomYPos -85, portraitSpritePath StoryLog_Sinclair, nameTagColor #8b9c15.
- `Story/StandingModel/Ep7_2/Sinclair_knight2.psb` children (local pos, order):
  `default` (0.145, 8.055) o1, rect 1745×1609; `face_idle` … `face_shork` all at (1.325, 13.020) o2..o13;
  `face_angry` (1.325, 13.020) o4, rect 173×180; `pivot` (1.320, 12.640) o15, 20×20.
- Assemble: pixel centre = pos×100; draw `default` then `face_angry` (sortingOrder), skip `pivot` and other faces.
  Face centre lands at (+118, +496.5) px from the body centre. Rendered output is correct:
  (survey scratch) sinclair_angry.png (also sinclair_shork.png, yisang_idleR.png).

**So yes: a default pose (default + face_idle, or default alone) builds from data with no guessed placement.**
What's still guesswork: automatic L/R gaze choice, the on-screen slot positions, bottomYPos/scale units (UI-canvas
staging, not needed for an export).

---------------------------------------------------------------------------------------------------------------
## 3. UI resources

Containered sprite folders (Resources_moved), with joins:
| Folder | Sprites | Named by | Join rate |
|---|---|---|---|
| `Buf/` status effects | 1767 | static `buff` (`id`, `iconId`) + loc `Bufs*` (2088) / `BattleKeywords*` (e.g. Burn) | 1699/1767 (96%) by id/iconId/Bufs id; rest named by BattleKeywords |
| `Sprite/SkillIcon/` (+ per-episode subfolders) | 3729 | static `skill` id, loc `Skills*` | 3491 loc / 3319 static |
| `Sprite/EgoGiftIcon/` | 574 | loc `EGOgift*` | 566 |
| `Sprite/PanicType/` | 103 | loc `PanicInfo` (`panicName`) | 102 |
| `Sprite/UserInfoBanner` / `UserInfoTicket_L` / `_R` / `UserinfoTicket_EGO_Bg` (profile cosmetics) | 100 / 94 / 90 / 179 | loc `UserBanner`, `UserTicket-L/R/EGOBg` (name + how obtained) | 96/97, 88/89 each |
| `Gacha/gacha_<N>_illust/` (banner_{en,jp,kr}, typo_*, illust) | 458 (74 banners) | loc `GachaTitle` | 74/74 |
| `Sprite/BattleAnnouncer` + `CollabAnnouncerFrame` | 73 + 6 | static `announcer` (`imgStr`), loc `Announcer` (60 names) | 62/67 images |
| `UIConfigs/LobbyBGM` (album covers bgmCover_*), `BossRaid`, `Railway` | 67/28/10 | loc `LobbyBGM` (385 strings) | not checked |
| `Story/Backgrounds` | 662 | `ScenarioMapCode.json` (70 ids, 1-3 parallax layers with depth + lightFilterColor) | 105 layers all found; scenarios use 565 bg ids, 55 via map code, 510 as direct sprite names |
| `Story/StoryPortrait` (log portraits), `Story/RPGPortrait` | 448, 8 | `portraitSpritePath`, player `portraitKey` | 624 codes resolve |
| `Sprite/UI/TutorialUI` | 1112 | per-language screenshots | — |
| `Sprite/StageMap` 386, `StageNodeCG` 316, `LoadCgThumbnail` 1129, `Chapter` 62, `Credits` 77, `ChoiceEvent` 159, `StoryTheater` 120, `Banner` 143, `Notice` 215 (per-lang) | | mostly id-named | — |
| `RPGSystem/Item` 174, `Sprite/RPGUI` 455 | | `rpg-loc-item` | not checked |

Base-game `*.assets` hold 7286 sprites / ~30 SpriteAtlases (MainChapter, Glossary, Formation, UserInfo,
SpriteAtlas_ItemUI…): the generic UI chrome (`MainUI_*`, `BattleUI_*`, `Icon_skillFrame_*`) — legacy limbex/ui.py
already dumps these + Buf icons, but they are not a browsable kind.

**Item icons are effectively absent**: static `item.spriteStr` (195 items) resolves to a catalog sprite 8 times;
only 109/200 loc item ids match any sprite name; `Sprite/Item` has 1 file. Don't promise an Items category.

Fonts: 54 Font objects (Noto CJK/Serif, Pretendard, SCDream, KOTRA_BOLD, Mikodacs, ExcelsiorSans, Corporate-Logo…) —
third-party licensed; recommend listing, not exporting.

Sensible browsable categories: **Status effects** (icon + name + desc, 96% named), **Skill icons** (already partly
via ego/extras), **E.G.O Gifts** (574 named, not covered by any kind), **Panic types**, **Profile cosmetics**
(banners/tickets with "obtained at" text), **Announcers**, **Gacha banners**, **Story backgrounds**.

---------------------------------------------------------------------------------------------------------------
## 4. Remaining extras (asset-backed, not covered by current kinds)
- **Announcers**: 64 static entries, 69 subtitle files `Localize/*/BattleAnnouncerDlg/*_Announcer_<Name>_<id>.json`,
  voice types per entry (`announcerKeywords`: Cheer, EnemyBreak…), images above; voices in FMOD banks.
- **RPG swarm mobs**: 72 `mobKey` records with `visualKey/visualFrameCount/visualFps` (+ dead/attack variants) over
  300 sheets in `RPGSystem/Swarm` (1403 slices). **206/206 frame counts match the sprite slices exactly** — a fully
  data-timed frame animation (e.g. swarm_larouge_spa_staff: 5 frames @ 7.317 fps, attack 6 @ 12).
- **Story CG Spine** (`Story/CG/Ep9_3/StorySpine_Sinclair/cg_40` + `Story/Spine`, 3 skeletons), scenario
  `spine` field (Spine_Cp6_5_1_*, Cp5_StorySpine) — fits the existing Spine path.
- Profile cosmetics, gacha banners, notices, loading-CG thumbnails, stage maps/node CGs, credits art,
  Mirror Dungeon event art (`Assets/Sprites/MirrorDungeon/Events/900011_파도소리가들려오는자판기.png` — Korean
  filenames), `Assets/Sprites/SkinPreview/SkinPreview-Archived` (229, dev leftovers), Sephirah art (`Sprite/Sepira`),
  Limtochess/SchemaCraft (34).
- Emotion bubbles referenced by scenario `emotion` (sprites in resources.assets, e.g. `emotions` texture).

---------------------------------------------------------------------------------------------------------------
## Surprising details
- NPC folder ids look like npcKeys but mostly aren't (51 agree / 95 don't); several folders share ids (9882, 999999).
- The standing-model "pivot" layer is a visible 20×20 marker with top sortingOrder — naive "draw all layers" puts a
  square on the forehead and stacks every face.
- L/R face sets are gaze directions, not mirrors.
- EN localization files ship Korean dev labels and '???' as NPC names (19 entities).
- Arknights collab story models are referenced but absent from this install (download-on-demand content).
- Script data is hand-typed: spaces around ':', typos (`waittme`, `waitime`, `fece_sad`, `ALL-1`), case variants.
- `RPGSystem` static is a heterogeneous bag (npc / spawn / dialogue / quest / pattern records in one list).
- `scenario-asset` and `skill-motion` tables are empty in the static snapshot; the real scenario asset map lives in
  the TextAsset `ScenarioModelCodeAddressable.json`.

---------------------------------------------------------------------------------------------------------------
## Implementation notes
Fits the existing architecture:
- **npc.py**: replace the folder-name name with the prefabKey → npcKey/playerId join (needs `RPGSystem` in STATIC and
  the rpg-loc npc/player/swarm files as LOC_TABLES; they're in the `RPGSystem/` subfolder, not the top-level split
  files). Placeholder filter (Hangul in EN, all '?') → fall back to folder name. Aliases as a search field.
- **story.py**: new entity granularity "character" = scenario model code (758) grouping its psb / standing sprite /
  portrait, named from ScenarioModelCodeAddressable (+ teller fallback). Facet by episode folder and by
  "has expressions". Preview = default + chosen `face_*` (skip `pivot`, sort by sortingOrder, pos×PPU, pivot 0.5);
  the expression list is the psb's face layers (+ L/R toggle). Export: assembled PNG per expression + the loose parts
  (already exported). ~40 lines of compositing (psb_assemble.py is the proof).
- **Backgrounds** as a story type: ScenarioMapCode gives multi-layer parallax composites (depth order).
- New UI kinds following the audio/story pattern (Entity per item/folder, facets, export loose sprites):
  status effects (Buf + buff/Bufs/BattleKeywords), E.G.O gifts, panic types, profile cosmetics, gacha banners,
  announcers (image + subtitle lines; audio via the existing FMOD/vgmstream route).
- Swarm mobs: frame sequences with data fps — maps onto the v0.4 frame-by-frame motion reader.

Out of scope: playing scenarios (slot staging, camera shakes, Transition/Filter/effectv2/dotween/lfx, bloodDust and
autoGlitch shaders, text effects), the runtime rule for automatic L/R gaze, UI layout rebuilding from MainUI atlases,
font export, combat or RPG simulation.
