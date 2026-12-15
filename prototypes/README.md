# GUI prototypes (throwaway)

Three takes on the same screen so we can pick a frontend: **egui**, **Slint**, **raylib + raygui**. Same features in
each (gallery, dense list, 270k-row asset table, filters, grouping, multi-select, inspector with battle-animation
playback, export panel), each in a different visual direction. None of them exports anything.

| | look | language | binary |
|---|---|---|---|
| `egui/` | "field terminal": ink black, brass accent | Rust | ~13 MB |
| `slint/` | "archive dossier": light paper, crimson accent | Rust + .slint | ~45 MB (unstripped) |
| `raygui/` | "retro dev tool": slate, teal, all-mono | C | ~1.5 MB |

`raylib-game/` is the second pass at raylib: one screen, drawn with the game's own UI sprites (`<pack>/ui/`) and
fonts (`<pack>/fonts/game/`: Mikodacs, Pretendard) taken from your install by hand for now; it falls back to plain
lines if they're missing. Every number on it comes from the extraction. Screenshots `screenshots/game-*.png`.

Screenshots: `screenshots/<proto>-{1-grid,2-list-kr,3-all-assets}.png`.

## Data pack

The prototypes read a private data pack built from your own extraction (never committed):

```
python -I prototypes/prep_data.py <limbex output dir> <game dir> <pack dir>
```

It writes the identity catalog (names en/kr, season, factions, traits from the game's own tables), 128px
thumbnails, battle-animation timelines decoded from the game's AnimationClips, the 270k-row sprite list, and
`ownership.tsv` (sprites the animations use vs what the exporter put in `poses/`). It also needs the Nanum
fonts (OFL) in `<pack>/fonts/`.

## Run

Point them at the pack with `LIMBEX_PACK=<pack dir>` (or pass it as the first argument).
`LIMBEX_DEMO=1|2|3` opens a preset state (grid / list + Korean / all assets) used for the screenshots.

```
cd egui   && cargo run --release
cd slint  && cargo run --release          # Linux needs fontconfig dev files (libfontconfig-dev)
cd raygui && cmake -S . -B build && cmake --build build && ./build/limbex-raygui   # Linux: X11 dev headers
```

Keys: arrows move, space selects, shift/ctrl click (and shift+arrows) for ranges, ctrl+A, esc clears, `/` search.
