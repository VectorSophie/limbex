# limbex

Pulls a Limbus Company sinner's art, animations and voice out of **your own installed copy of the game**:
skill icons, battle poses, Spine animations (converted to `.skel` for Slay the Spire 2 mods), E.G.O art and
cut-ins, effects, status icons, story sprites, battle/lobby/story voice lines with subtitles, and sound effects.

This repo contains **only code**. No game files are included, and none should ever be committed. What you
extract is Project Moon's work: use it for personal projects and mods, and don't re-upload it.

## Quick start (Windows + Steam)

1. Install Limbus Company from Steam and **start it once**, letting it finish downloading. Most of the art is
   downloaded on first launch, not installed with the game.
2. Install Python if you don't have it: open a terminal and run `winget install Python.Python.3.12`
   (or use the installer from python.org and tick "Add python.exe to PATH").
3. Download this repo: green **Code** button > **Download ZIP**, then unzip it. If you use git, run
   `git clone --recursive <url>` instead.
4. Double-click **`run.bat`**. The first run spends a few minutes setting up.
5. Pick a sinner by number or name. Several work too: `8,2`. Or type `all`.

Output goes to `Desktop\LimbusExtract\<Sinner>\`. Every sinner folder has a `README.txt` explaining its
folders. The first run reads the whole game, about 5 minutes. Each sinner after that takes 1 to 3 minutes and
2 to 4 GB.

### .skel files (Slay the Spire 2)

Converting Spine animations to `.skel` uses
[SpineSkeletonDataConverter](https://github.com/wang606/SpineSkeletonDataConverter). It is under the
PolyForm Noncommercial license, so it isn't bundled here.
- **Windows:** limbex offers to download the converter from its author's GitHub release.
- **Linux/macOS:** limbex builds it from the `tools/SpineSkeletonDataConverter` submodule. This needs
  `cmake` and a C++ compiler.

If you say no, the `.skel` step is skipped and you still get the game's original Spine `.json` files.

## If it can't find your game

limbex looks in these places:
- the Steam install, using the registry on Windows or `~/.steam` on Linux;
- every Steam library listed in `libraryfolders.vdf`;
- `X:\SteamLibrary` on each drive.

If it still fails, it asks you to paste the folders. You can also pass them yourself:

```
run.bat ishmael --game "D:\Games\Limbus Company" --cache "C:\Users\me\AppData\LocalLow\Unity\ProjectMoon_LimbusCompany"
```

- **Game folder:** in Steam, right-click Limbus Company > Manage > Browse local files.
- **Download cache:** `%USERPROFILE%\AppData\LocalLow\Unity\ProjectMoon_LimbusCompany`. Paste that into
  Explorer's address bar.
- **Linux (Proton):** limbex checks
  `steamapps/compatdata/1973530/pfx/drive_c/users/steamuser/AppData/LocalLow/...` on its own.
  Run `./run.sh` instead of `run.bat`.
- **Copied from another PC:** put the `ProjectMoon_LimbusCompany` cache folder next to the game folder, or
  pass both with `--game` and `--cache`.
- **No Python launcher (`py`) on Windows:** reinstall Python with the "py launcher" option ticked.

## Options

```
python -m limbex [sinners] [--game DIR] [--cache DIR] [--out DIR] [--only art,voice,skel,ui]
                 [--png fast|balanced|small] [--ui-kit] [--lang en|kr|jp] [--zip] [--jobs N] [-y]
```

- `--only voice` re-runs just the voice step. Files already extracted are skipped.
- `--lang` sets the language of the story subtitles in `transcript.tsv`.
- `-y` answers yes to every question, for running without prompts.
- `--png fast|balanced|small` sets PNG compression. All are lossless; `fast` (default) is about 3× quicker than
  `balanced` and makes files about 19% bigger.
- `--ui-kit` also exports the shared UI kit (every status icon, sin and damage-type icon; about 9,000 sprites).
  It's off by default.

## Known limits

- **Poses are frames, not a skeleton.** Limbus animates battles by swapping whole-body pose images.
  `clips/*.json` record which pose shows when. Spine is only used for cut-ins, hair and idles.
- **Other characters can appear.** Some files pack in other characters, such as a partner or an enemy version.
  limbex sorts these into `other/` by sprite sheet. E.G.O cut-ins can include shared backgrounds.
- **A few story voice lines may be missing.** The game sometimes doesn't ship them, and the count is reported.
- **Older Windows filesystems** treat names that differ only in case as the same file, for example
  `ahab_ism.png` and `Ahab_ism.png`. One of the two may overwrite the other.
- **Tested only on Linux,** against a Windows install's files. The Windows path detection hasn't been
  run on a real Windows machine yet.

## Development

```
python -m venv .venv && .venv/bin/pip install -e . pytest && .venv/bin/python -m pytest tests
```

| Module | What it does |
|---|---|
| `sinners.py` | the 12 sinners: ids and the spellings the game uses (`Ishmeal`, `Heathclif`, ...) |
| `paths.py` | finds the Steam install and download cache |
| `index.py` | one-time scan of every bundle, cached in `<out>/.index` |
| `unity.py` | UnityPy loading; pulls in the bundle a sprite's texture lives in when it isn't loaded |
| `identities.py` | per-identity export: sorts sprites by sheet, follows the prefab's references |
| `extras.py` | E.G.O, effects, status icons, story art |
| `voice.py` | FMOD banks: battle/lobby voice, SFX, story voice and its transcript |
| `spine.py` | `.json` to `.skel` 4.2.11 conversion, checked by reading each file back |
| `ui.py` | shared UI kit: status icons, sin and damage-type icons |

Dependencies: [UnityPy](https://github.com/K0lb3/UnityPy) (MIT),
[fmod_toolkit](https://github.com/K0lb3/fmod_toolkit) (ships the FMOD library; FMOD's own license applies),
and Pillow.
