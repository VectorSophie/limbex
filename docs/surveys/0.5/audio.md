# v0.5 survey: audio, subtitles and playback

This was read-only research. Scripts are in `(survey scratch) scripts/`. The data they derived (JSON metadata only, no audio) is in `(survey scratch) tmp/`: `meta.json` holds per-clip vgmstream metadata, `paths.json` the strings-bank paths, and `eff.json` the story line → clip map. All decoded test WAVs have been deleted.

Bank directory: `LimbusCompany_Data/StreamingAssets/Assets/Sound/FMODBuilds/Desktop` (`paths.bank_dirs`). It holds 1,839 files, 8.6 GB.

## 1. Bank structure

**Pairs.** Every logical bank is two files:
- `X.bank` holds the FMOD Studio event metadata and has no audio. None of the 929 non-assets banks yields any clips.
- `X.assets.bank` holds one FSB5 with the audio as subsounds.

The exceptions are `Master.bank`, `Master.assets.bank` (494 B), `Master.strings.bank` and nine more 494-byte empty `.assets.bank` files: `7D112B`, `S908A`, `S12222B`, `RPC_CP10_ROUTE_C2` and five `RPG_CP10_*`. vgmstream reports "failed opening" for all ten empty ones.

**Totals.** Fresh `vgmstream-cli -I -m -S 0` over every bank finds 64,879 clip instances with 63,681 distinct names. 873 names appear in more than one bank; for example the BGM "Fly, My Wings" sits in BGM_Default_S2_3, S4_3 and S7_2.

**Codecs.** Two codecs are used:
- FMOD FADPCM (4-bit ADPCM): voice, story, announcer, RPG voice.
- FMOD "Custom Vorbis": BGM, SFX, UI, part of RPG.

Sample rates are 48 kHz (52,282 clips), 28 kHz (12,373) and 44.1 kHz (224). 48,693 clips are mono and 16,186 stereo.

**Groups.** The prefixes below follow `kinds/audio.py`'s `category()`; the bank counts are logical banks (the cached index counts both files of a pair).

| group | banks (prefix) | clips | median / p95 length | total |
|---|---|---|---|---|
| BGM | 57 `BGM_*` | 538 | 98 s / 231 s (max 341 s) | 17.9 h |
| Voice_Default (identity lobby/battle, E.G.O) | 33 `Voice_Default_0`, `_S{2..8}_{1..4}` | 12,291 | 1.9 s / 16.9 s | 14.6 h |
| Announcer | 8 `Voice_Battle_Announcer_*` | 2,026 | 7.9 s | 4.8 h |
| Title (login lines) | `Voice_Title` | 48 | 1.4 s | |
| SFX | 39 `SFX_*` | 10,357 | 2.0 s | 8.5 h |
| UI | `UI` | 280 | 1.5 s | |
| Story / event / "nD" story voice | 404 `S*`, 165 `E*`, 35 `ES*`, ~150 `{1..9}D*` | 34,957 | 4.7 s / 10.8 s | 50.7 h |
| RPG (CP10 "Walpurgis RPG") | 29 `RPG_*` + `RPC_*`, `CP10-RPG-A` | 4,223 | 4.7 s | 6.4 h |
| ProjectGS | 1 | 159 | 2.9 s | |

**Clip names (FSB5 subsound names).** These are the designer's source-file names:
- Identity voice: `smalltalk_10310_1`, `get_10310_1`, `lobby_morning_<id>_<n>`, `battle_s1_10717_1_3`, `battle_s3_10108_1_3-01`, `battle_awaken_20201_1` (E.G.O), `battle_speechbubble_*`, `battle_react_10710_1`.
- Season boss/story-battle voice: `9SV-BAT1-BR3-3`, `85SV-048_4-01`, `10SV-088_a-03`.
- Announcer: `announcer_cheer_12_1` (12 = announcer id).
- Story: `S1001V-683` (S<chapter session>V-<take>), `E001-142`, `1D101A-03`, `GSV-071`.
- RPG: `LCB_02_EmotionVoice_1_A`.
- SFX: e.g. `ringsmeur_3_4-1`, `SFX_Cotton_Crumble_SoftNew`.
- Early BGM: Korean source-file names such as `LC_1장_적전투_초반부_BGM_(완성본_LOOP)`. Later BGM matches its event name (`Battle_Cp10_Boss_14`).

**Event names and GUIDs can be fully recovered** from `Master.strings.bank`. Its `STDT` chunk is a radix trie: 8-byte nodes, a sorted GUID array, a string pool, and guid→leaf and parent tables (layout from github.com/wheatleyinspace/fmod-bank-tools, docs/STRINGS_BANK_SPECIFICATION.md). My reimplementation is `scripts/strings_bank.py`, about 40 lines, standard library only. It recovers **70,604 paths, matching all 70,604 GUIDs**:
- 68,665 `event:/`, broken down as `Voice_Story/<bank>/…` 43,338, `Voice/…` 12,341, `SFX/{Battle,Story,EGO,UI,TopOper,Gatcha}/…` 10,512, `BattleAnnouncer/<id>/…` 1,976, `BGM/{Battle,Story}/…` 498.
- 1,863 `bank:/`.
- 42 `parameter:/`, e.g. `parameter:/RandomBGM`, `PhaseChange`, `Ishmael`, `vocalChange`.
- 21 `bus:/`, including per-season voice buses `bus:/Master/Voice/Voice_Season1..6`.
- 13 `snapshot:/`.

**Event leaf = clip name in most cases.** 60,775 of the 63,681 clip names equal an event leaf, for example `event:/Voice/battle_s3_10108_1_3` → clip `battle_s3_10108_1_3` and `event:/Voice_Story/S1017B/S1001V-683` → clip `S1001V-683`. For `Voice_Story` the event folder is the story/bank id: in 34,831 of 39,173 events whose clip exists, the folder equals the bank holding the clip.

**Where the name join fails:**
- 6,349 events have no same-named clip: SFX 1,440, Voice 526, BGM 178, story ~4k. Many of these are events with differently named or multiple instruments, or lines whose clip is not shipped.
- 975 clips have no same-named event (`newChain (#)`, `LC_Credit_#`, the Korean-named BGM, …).

Building an exact event → instrument → subsound map for these would mean parsing the event metadata in each `X.bank`. Open-source parsers exist (FModBankParser, ReBank). **I did not attempt it.**

**Static data references events by path or leaf.** Examples:
- `schema-craft-enemy-set.bgm` = `"Battle_Cp1_Ally_1,Battle_Cp1_Enemy_1"`.
- `boss-raid.bgm` and `dungeon.mainBGM` hold `event:/BGM/...`.
- `RPGSystem.fmodEvent` / `bgmId` / `bgmBankId`.
- `projectgs-lessons.voiceEvent` = `event:/Voice_Story/ProjectGS/GSV-078`.
- `announcer[].announcerKeywords` = `{voicetype, path:"announcer_cheer", index:2}`, which combines into `announcer_cheer_<id>_<1..index>`.

Of the 142 BGM events referenced in static data, all 142 exist as events but only 82 have a same-named clip. Cp1–4 tracks use the Korean filenames.

## 2. Subtitles

**Voice-line text tables.** All are `{"dataList":[{"id": "<clip name>", "dlg": …}]}`, and **the id is the clip name** (no separate voice-id field). The same counts hold in en, kr and jp:

| table (Localize/<lang>/) | ids | ids with an exact clip |
|---|---|---|
| `PersonalityVoiceDlg/*_Voice_<Sinner>_<Identity>_<id>.json` (201 files) | 4,782 | 4,652 |
| `EGOVoiceDig/*_Voice_EGO_<Sinner>_<n>.json` (14; the "Dig" typo is the game's) | 388–389 | 267–268 |
| `BattleAnnouncerDlg/*_Announcer_<Name>_<id>.json` (69) | 2,015 | 1,927 |
| `*_BattleSpeechBubbleDlg*.json` (12 update splits) | 1,624 | 1,432 |

Personality rows also carry `desc` with a human label ("Morning Greeting", "Chatter #1"). `EN_AnnouncerVoiceType.json` labels the announcer categories.

**Voice_* clip coverage** (14,269 clips across `Voice_Default_*`, `Voice_Battle_*` and `Voice_Title`). EN, KR and JP give the same result: 8,394 exact plus 195 via `-NN` stripping, **60.2%**.

| family | clips | with text |
|---|---|---|
| lobby/profile (get, lobby_*, smalltalk, formation, gacksung, choice_*, battle_clear/select/…) | 5,040 | 4,740 (94%) |
| announcer | 1,950 | 1,930 (99%) |
| E.G.O awaken/erosion | 259 | 250 |
| skill lines `battle_sN_*` | 3,319 | 407 (12%) |
| season battle `NSV-*` | 2,648 | 804 |
| personal `special_NN_s*` | 183 | 0 |
| `login_*` (title screen) | 48 | 0 |
| other | 822 | 458 |

**Skill voice lines mostly have no subtitle text anywhere in the game data.** The skills localization only has name/desc/coin/abName/flavor fields. The 407 skill lines that do have text come from BattleSpeechBubbleDlg, so they are lines shown as a speech bubble. This suggests the game does not subtitle most battle skill voice.

**Story text.** Story lines join through the cached `Story/Effect/<story>.json` TextAssets (990 in the catalog). `voice.story_effects()` already reads them. Each entry is `{"id": line, "voice": "S1001V-683", "bgm": …, "soundeffect": …, …}` and joins by (story, id) to `Localize/<lang>/StoryData/<LANG>_<story>.json` (`model`, `teller`, `title`, `content`):
- 34,774 voiced story lines across 744 stories.
- Text exists for 34,772 (EN), 34,772 (KR) and 34,764 (JP).
- The lines reference 34,614 distinct clip ids, of which 34,269 (99.0%) are present in the banks.
- 3,331 story-bank clips (`S#V-#`) are referenced by no Effect json. These may be cut lines, or stories whose Effect json is not in this cache.

`model` is a Korean key such as `이스마엘`. The display name comes from `<LANG>_ScenarioModelCodes-AutoCreated.json` (758 rows `{id, name, nickName}`, e.g. `시간살인마변신` → "The Time Ripper" / "時間殺人鬼").

**Worked examples:**
- Identity voice: `smalltalk_10310_1` is in Voice_Default_S5_3.assets.bank, subsong 61, 20.17 s. Its text is in `EN_Voice_DonQuixote_Bloodfiend_10310.json` with desc "Chatter #1"; EN: "Father's strength and will are greater than those of anyone…", KR "어버이께서는… 누구보다 강한 힘과…", JP "父上様は…誰よりも強い力と…".
- E.G.O voice: `battle_awaken_20201_1` (Voice_Default_0) → "Faust knows all outcomes."
- Season battle voice: `9SV-BAT1-BR3-3` (Voice_Default_S7_2) → BattleSpeechBubbleDlg-a1c9p3 "Breaking through." (desc "베스파 9스킬 1").
- Announcer: `announcer_cheer_12_1` (Voice_Battle_Announcer_S3) → Angela: "I am the best in a majority of work fields, but 'cheering'…".
- Story: S1003B line 35 → clip `S1001V-035` in S1003B.assets.bank, subsong 57, 4.43 s, speaker model `파우스트` → Faust / 파우스트 / ファウスト: "In the absence of a reasonably justifiable cause, such as a contract, engaging in battle…" (KR "의뢰와 같은 합리적인 이유가 없는 한…", JP "依頼のような合理的な理由がない限り…"). S1003B has 137 lines, 107 of them voiced.

**Other text tables:**
- `BgmLyrics/*` (17 songs) and static `bgm-lyrics` (`{bgmname:"Credit_101", lyricslist:[{num, EN, KR, JP}]}`) have **no timing**, only line order. The timing presumably lives in FMOD event markers, which I did not verify.
- `EN_ProjectGSSpeech.json` ids (`project_gs_speech_*`) match no clip; ProjectGS voice is `GSV-###` via `projectgs-lessons.voiceEvent`.
- `AbDlg_<Sinner>` (abnormality-event lines) has `voicefile` = 0 or absent: unvoiced.
- `Localize/etc/VoiceTable.json` lists voice prefixes plus explicit keys (`battle_react_*`, `8SV-*`, `10SV-*`, `85SV-*`). Its purpose is unknown; my guess is a list of which battle lines get speech bubbles. It contains the typo prefix `"batlte_react"`.

## 3. Playback

- **Decode** with `vgmstream-cli -i -s <n> -o x.wav <X.assets.bank>` (`voice.decode`), or `-p` to stdout. Times here, single process: 3–13 ms per voice/SFX/story clip, ~130 ms for a 90 s stereo BGM (17.3 MB WAV). Listing every subsong of a 1,481-clip bank (`-I -m -S 0`, SFX_10) takes 0.49 s; all 1,839 banks list in ~2.3 s with 4 procs.
- **Durations** come free from that listing: `numberOfSamples / sampleRate`, plus `streamInfo.index` and `name`.
- **Loop points** are effectively absent from the FSB data. Only **6 of 64,879 clips** carry FSB loop info, all BGM: e.g. "Between Two Worlds … [Game Loop Part2]_loopPoint" (start 82,640, end 8,190,714) and "AbChoiceUi_BGM". 55 BGM clips are named "LOOP" but have no loop points. BGM looping and section changes live in the FMOD event timelines and parameters (`RandomBGM`, `PhaseChange`, `vocalChange`) inside `X.bank`, which vgmstream does not read. Static `dungeon.isMainBGMLoop` only says "loop it".

## Surprising details

1. **The cached clip index at `/data/jackb/limbus-game/limbex-out/.index/clips.json` is stale.** Its signature (`1839:8601150936`) lacks the current `vgmstream:` prefix, so it was made by an older build or the FMOD fallback. It lists 63,269 clips against 64,879 actually present. `Voice_Default_S5_3` shows 9 SFX in the cached index but really holds 517 clips, including Bloodfiend Don's lines, and RPG_CP10_F4_B is missing 457. Because the current code's signature differs, it will rebuild; any old exports made from that index were incomplete.
2. `Master.strings.bank` names banks that are **not shipped**: `BGM_Story_S8_2`, `RPG_CP10_THEATER_A/B/C`, `RPG_CP10_EMOTION_A`, `RPG_CP10_COMMON_P3` and the `Temp_*` banks (including `Temp_DoNotIncludeBuild`). It also contains `event:/Voice_Story/...` events for lines with no clip. Shipped banks it does not list: `CP10-RPG-A`, `S908A`.
3. **Story clip ids name the recording session, not the story.** `E615I` line 0 plays `S651V-1157`, and S1003B plays `S1001V-*`. The bank is nevertheless the story id: 59 lines are exceptions, e.g. 3D308B uses clips in 3D309I1.
4. `battle_sX_…-01..-04` are **separate events** (each has its own `event:/Voice/...`). Each part runs about as long as the base clip, so they look like per-coin or per-hit lines rather than splits of one recording. This is inferred; I did not verify it.
5. The Story Effect `voice` field also holds dialogue blips (`D_Normal`, `D_Tick`, `D_Click`, `D_Tok`) that are not clips. Effect jsons also carry `bgm` (event leaf names such as `StoryNervous`), `soundeffect` (comma lists such as `SFX_MetalCrumble, SFX_Spring_2`) and `produce` (`bgmEvent:BGM/Battle/Battle_Cp10_Boss_4,bgmLabel:…`). That is enough to reconstruct a scene's soundscape by name.
6. `kinds/audio.py`'s `category()` puts the `{1..9}D…` banks (about 150 logical banks with StoryData `EN_1D101A.json` etc.) in **"Other"** even though they are story voice. `RPC_CP10_ROUTE_C2` is filed as RPG and `CP10-RPG-A` as Other.
7. `Voice_Default_*` banks also contain SFX (Voice_Default_S5_3: `SFX_Whip_Hit_*`, `devaci_alarm`). Voice clips are mostly 28 kHz FADPCM; SFX and BGM are 48 kHz Vorbis.

## Implementation notes

**Fits the architecture:**
- **Backend:** decode on demand into the preview cache with the existing `voice.decode` / `deps.vgmstream()`. A clip takes milliseconds; BGM takes ~0.1 s and 10–60 MB of WAV, so either decode BGM per play or cap the cache. The index entry `(bank, subsong, name, duration, rate, channels)` comes from the same `-I -m -S 0` listing `list_bank` already runs; keep the extra fields instead of discarding them.
- **Event names:** include `strings_bank.py` (about 40 lines, standard library) so clips can be listed under event paths (`Voice/…`, `SFX/Battle/…`, `BattleAnnouncer/<id>/…`, `Voice_Story/<story>/…`), with the clip name as fallback.
- **Subtitles:** one id→text dict per language from the four tables above. Story subtitles come from Effect json + StoryData + ScenarioModelCodes; `voice.story_jobs` already does this join. Show `desc` as the line label. Say plainly that most skill lines have no text in the game.
- **Encounter / identity linking:** voice ids embed personality/E.G.O ids (`10310`, `20201`) and announcer ids, the same join `battle_jobs` already uses. Story audio joins by story id.
- **Frontend:** raylib 5.5's raudio (miniaudio) plays WAV directly with `LoadMusicStream` + `UpdateMusicStream`, giving play/stop/seek and whole-track looping. No new dependencies are needed.

**Out of scope or not reliable:**
- FMOD event playback semantics: loop regions, BGM section/parameter transitions, randomized multi-instruments, the 6,349 events without a same-named clip, and Korean-named BGM → event mapping. These need event-metadata parsing or the FMOD Studio runtime.
- Timed lyrics: no timing exists in the localization data.
- Dialogue blips (`D_*`).
- Mixing buses and snapshots.
- Unshipped banks.

What I skipped: I did not parse `X.bank` event metadata, did not verify the per-coin meaning of `-NN`, and did not check the Windows vgmstream build. The match rates count clips present in this install only.
