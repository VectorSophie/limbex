# Getting started

## Before the first launch

Start Limbus Company once and let it finish its in-game download. Steam installs only part of the game; most art,
animation and sound is downloaded by the game itself into a separate cache folder. limbex reads both.

## Install

| Platform | Package | Run |
|---|---|---|
| Windows 10/11 (x64) | `limbex-<version>-win64.zip` | unzip anywhere, run `limbex.exe` |
| Linux (x86-64, glibc 2.28+ from 0.4.0; 0.3.0 needs 2.38+) | `limbex-<version>-linux64.tar.gz` | unpack, run `./limbex` |

On Linux the window needs X11 (or XWayland) and an OpenGL library, `libOpenGL.so.0` from libglvnd, which any desktop with a graphics driver has (a minimal server image may not: install `libglvnd-opengl` or `libopengl0`).

The packages are self-contained: a Python runtime, the libraries and the audio decoder are inside. Keep the folder
together; nothing is installed system-wide and nothing is written outside your user's data folder (or the package
folder in [portable mode](configuration.md#portable-mode)). To uninstall, delete the folder and limbex's data
folder ([where it is](configuration.md#where-limbex-keeps-its-data)).

Each release lists SHA-256 checksums for its archives. On Windows: `Get-FileHash limbex-0.3.0-win64.zip`; on
Linux: `sha256sum -c SHA256SUMS`.

## First launch

1. limbex looks for the game: Steam's install folder and every Steam library (Windows registry, `~/.steam`,
   `~/.local/share/Steam`, Flatpak Steam), then each drive's `SteamLibrary`. On Linux it also finds the Proton
   prefix's download cache.
2. It builds its index: a progress bar while it reads the metadata of every asset bundle. This takes about a
   minute on a fast desktop and about 4 minutes on a 4-core laptop (measured: 73 s and 232 s); cards appear as soon
   as the index is ready.
3. It copies a few of the game's interface sprites and fonts from your install into its data folder so the
   window looks like the game. Until then (or if they can't be found) it uses a plain built-in look.

Later launches take a few seconds. After a game update limbex notices which bundles changed and re-reads only
those.

### If the game isn't found

limbex shows which folder is missing and a button to choose it.

- **Game folder:** in Steam, right-click Limbus Company → Manage → Browse local files. It contains `LimbusCompany_Data`.
- **Download cache:** `%USERPROFILE%\AppData\LocalLow\Unity\ProjectMoon_LimbusCompany` on Windows. On Linux with
  Proton: `<library>/steamapps/compatdata/1973530/pfx/drive_c/users/steamuser/AppData/LocalLow/Unity/ProjectMoon_LimbusCompany`.
- **A copy from another computer:** copy both folders anywhere and choose them in SETTINGS (or pass `--game` and
  `--cache` to the command line).

## Browsing

- Tabs at the top switch category. Values next to them filter (ctrl+click to combine); the row below chooses how
  cards are grouped.
- `/` focuses search. Names match in English, Korean and Japanese, and so do internal ids.
- **CARD ART** switches every card between Uptie 1 and Uptie 3 art (identities) or awakening and corrosion art
  (E.G.O); the switch in the inspector overrides one card.
- Each tab keeps its filters, search, scroll position and selected entry; going back to a tab shows it as you left
  it.
- **Encounters** lists every stage by mode and where it is (a Canto, a Mirror Dungeon theme pack, a Railway line, a
  Reflectrial raid, a Schemacraft floor). The inspector shows its waves: the battle map, then each unit with count,
  level and place; click a unit to open its Enemies entry.
- **Story** has a Characters type (standing art with an **Expression** row), **Cutscenes** (in-battle cutscene prefabs)
  and **Dialogue**: every story whose text survives, retired events included, with its lines in order and what else
  survives said plainly (voiced or not, speakers without standing art). Click a line to read it in full; voiced lines
  play.
- The **Event** facet groups entries by the release that added them (an event, a Walpurgis Night, a Canto part, a
  Mirror Dungeon season), across tabs.
- **Backgrounds** holds the battle maps (as the game flattens them) and story backgrounds; **Resources** the
  interface art by category (status effects, skill icons, E.G.O gifts, banners, announcers…), named in your
  language.

## The inspector

- **ART** shows the card art. **SPRITES** lists the distinct sprites the current animation uses.
- **ANIMATION** plays the battle animations. Actions are grouped (idle/move, skills, defense, reactions, extra).
  When an action has variants, one row per parameter appears above the stage: a form, a weapon, a bullet, a kill
  ending. Your choice of a global parameter such as the form carries over to the next action.
- Space pauses, the bar scrubs, `LOOP` and the speed buttons do what they say; `i` shows the game's internal names
  for everything on screen.
- Labels in parentheses tell you how sure limbex is: **(inferred)** for a label deduced from indirect evidence,
  **(unconfirmed)** for alternatives limbex found but can't name, **(muted)** for a branch the game stores muted
  (the game may unmute it in code, or it may be an unused take).
- **LINES** (identities, announcers) and the **Audio** tab list playable clips with their subtitles in your language:
  a story bank's lines in scene order with who speaks them, an identity's voice lines with their labels. Click a line
  to play it; clips are decoded the first time.
- A first preview of a large identity or E.G.O can take a few seconds (the game's files are unpacked); the loading
  line counts the seconds, and selecting another entry moves on. Later visits are instant.
- "Effects not drawn: sprites only" means the animation also switches on particle effects. limbex lists them
  (top left of the stage) and exports their raw data, but doesn't render them.

## Exporting

1. Select cards: double-click, space or ctrl+click; shift selects a range; ctrl+A selects everything shown.
2. Tick what to include in the bottom bar (battle sprites, portraits, Spine, animations, particle data…).
3. Choose a folder or ZIP and press **EXPORT**. Progress and a cancel button appear; cancelling leaves nothing
   half-written in the output folder.

**···** next to EXPORT opens every option: archive type, folder layout, PNG compression, Spine format (the game's
original `.json`, converted `.skel`, or both), animation frame rate, scale and format, what to do with existing
files, and presets. Choices are remembered.

For a single animation use **EXPORT THIS** or **EXPORT ACTION** in the inspector. See
[export-formats.md](export-formats.md) for what each option writes.

### Converting Spine to .skel

The game's Spine animations are exported as the original `.json` + atlas. Converting them to binary `.skel`
(Spine 4.2.11, used by Slay the Spire 2 mods and newer runtimes) needs SpineSkeletonDataConverter by wang606,
which is under the PolyForm Noncommercial licence and is therefore not bundled. The first time you choose `.skel`,
limbex shows the licence and offers to download the author's pinned release (its SHA-256 is checked before it is
kept), or lets you pick a copy you already have. Without it, everything else still exports.

## Keys

| Key | Where | Does |
|---|---|---|
| `/` | anywhere | search |
| ctrl+A / esc | grid | select all shown / clear selection |
| space | grid / inspector | select card / play-pause |
| arrows | grid | move |
| enter | anywhere | export the selection |
| `i` | inspector | internal names |
| F1 | anywhere | diagnostics (ctrl+C copies a report) |
