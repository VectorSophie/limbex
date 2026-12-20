# 0.5 data survey (2026-12-20)

Read-only surveys of the data behind 0.5's content, done before implementation. The detail is in the three files
here; this page is the summary and the plan. All counts are from the 2026-12-20 install, and the key claims were
re-checked by hand: the assembled standing pose, the flattened battle-map art, and the audio index and categories.

| Area | What the data has | What limbex can build | Out of scope |
|---|---|---|---|
| Encounters ([detail](encounters-backgrounds.md)) | A navigable hierarchy per mode, with localized names for most levels (`StageChapterText`, `UnlockCode`, `StageNode`, theme packs, raids). A stage carries its waves, unit counts and levels, map, BGM events, story scenes and node art. | An Encounters browser: mode → chapter / pack / line / raid / floor → stage → waves, linking each unit to its Enemies entry. | Mirror Dungeon run generation and mechanics; combat |
| Battle backgrounds | 334 map prefabs (`BattleMapPreset_<mapName>`). 301 of the 304 map names stages use resolve. 330 prefabs point to a flattened 2000×1200 composite (`_defaultMapSprite`). | Backgrounds: the composite as preview and export, the layers as parts, the stages that use each map. | Live layered or animated scenes (perspective, shaders, particles) |
| Story backgrounds | 662 flat sprites, referenced by the scene scripts' `bg`. All 565 distinct names resolve. 70 multi-layer entries (`ScenarioMapCode`). | Story backgrounds by episode, plus the scenes that use each. | Scenario playback |
| NPC names ([detail](npc-story-ui.md)) | RPG NPC names in `RPGSystem/*_rpg-loc-npc-*`, joined through the static `RPGSystem` table's `prefabKey`. The folder number is not the key. | Real EN/KR/JP names for 153 of 191 NPCs. Placeholders fall back to the folder name. Aliases are searchable. | |
| Assembled story sprites | 382 standing models: flat layer prefabs with positions and sort orders, plus `default` and `face_*` layers and a `pivot` marker to skip. Scripts pick a face (`feeling`) per line. About 712 of 758 model codes are named. | Story characters with an expression picker, assembled from data with no guessed placement. Exported as assembled PNGs plus parts. | Choosing left/right gaze automatically; screen staging |
| Audio ([detail](audio.md)) | FMOD banks: 64,879 clips. Event paths are recoverable from `Master.strings.bank`. Subtitles: the text id is the clip name (60% of voice clips; about 100% of 34,774 story lines through the scene scripts). Decoding takes 3–130 ms per clip; loop points are effectively absent. | In-app playback (decode on demand, raylib audio), subtitles in EN/KR/JP, speaker names, and clips browsed by event path. | FMOD event behaviour (loop regions, BGM sections, random variants); timed lyrics |
| UI resources | Status-effect icons 1,699 / 1,767 named, skill icons 3,491 / 3,729, E.G.O gifts 566 / 574, panic types, profile banners and tickets, gacha banners, announcers. Item icons mostly don't resolve (8 / 195). | A Resources tab with a category facet, named from localization. | UI layout reconstruction; fonts (third-party licensed: listed, not exported) |
| Extras | Announcers (64, with voices and subtitles); RPG swarm mobs (frame counts and fps in data); story CG Spine (3–4); loading and stage-node art; tutorial screenshots; notices. | Announcers with audio; swarm mobs on the frame-motion reader; the art folders by category. | |

Fixed first, from what the survey found in the released app: 152 story-voice sound banks (`1D101A`…) were
categorised "Other" in the Audio tab.

## Decisions (maintainer, 2026-12-20)

- **Encounters:** a new Encounters tab: mode → chapter / pack / line / raid / floor → stage. A stage shows its
  waves and units, each unit opening its Enemies entry, plus its battle map and story scenes.
- **Story characters:** inside the Story tab, as a Characters type beside CGs and backgrounds. One entry per
  character code, named, with an expression picker and the scenes they appear in.
- **Resources:** one Resources tab with a category facet (status effects, skill icons, E.G.O gifts, banners,
  announcers, loading art…), plus a separate Backgrounds tab for battle and story backgrounds.
- **Playback,** in all four places:
  - the Audio tab's clip list;
  - identity voice lines;
  - story scenes' voiced lines in order, played one by one (no scene playback);
  - announcers' lines.
  Subtitles in EN, KR and JP wherever the game has text.

Order: NPC names, story characters, Backgrounds, Resources, playback and subtitles, Encounters, extras.
