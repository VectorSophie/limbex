# limbex beta: a quick guide

Hey, thanks for trying limbex!

## What it is

limbex lets you browse and export Limbus Company's art, animations and audio from the copy of the game already on
your computer. That covers identities, E.G.O, enemies, stages, NPCs, story characters, backgrounds, UI icons, voice
lines and music. Click around, find what you want, and export it as PNGs, animation frames, sprite sheets, Spine
skeletons or WAVs, ready to use in a mod, an edit or a fan project.

## Recently added (0.5.2)

- **Animations are ready to use:** every action exports as a sprite sheet, with JSON that Aseprite-style importers
  read (Godot, Phaser, Unity). Want every frame as its own PNG? Pick "PNG frames" in the export options.
- **Godot:** each character comes with a ready `AnimatedSprite2D` scene. Drop the `animations` folder into a project
  and every action plays from the same spot.
- **Spine rigs for modding (Slay the Spire 2 and co.):** tick "Battle animation (Spine)" to get a character's battle
  animations as a Spine rig (`.skel` + `.atlas` + `.png`), plus loose images if you want to re-rig it in Spine.
- **Tidier folders:** the raw game data animators can't use is now an opt-in, and Hanafuda Ishmael no longer gets a
  "Meursault" folder full of her own frames.

## How it works (no jargon)

1. **It reads the game you already have.** Limbus keeps its art in big packed files. limbex reads their "table of
   contents" (not the pictures themselves), which is why the first scan is quick and light.
2. **It connects the dots.** A character isn't one file: their body parts, weapons, effects and animations are
   spread across many files. limbex follows the same links the game follows, so what you see is what the game
   actually shows, grouped and named properly in English, Korean or Japanese.
3. **It only does the heavy lifting when you ask.** Pictures and animations are unpacked when you click something
   or export it. Your selection always goes first, and limbex keeps an eye on free memory so your PC stays usable.
4. **It keeps up with patches.** When the game updates, limbex re-reads only what changed and refreshes only the
   affected categories, usually in seconds.

## It's fully local

- **Nothing is uploaded and nothing is downloaded.** limbex makes no network requests at all. The one exception is
  an optional Spine converter, which it asks you about first.
- **It never changes the game.** It only reads the game's files, and it's safe to run while Limbus is closed.
- **Everything it makes stays in one folder:** `%LOCALAPPDATA%\limbex` on Windows, `~/.cache/limbex` on Linux.
  Delete that folder and limbex is gone.
- **No game files are bundled with limbex,** and please don't re-upload what you export. The art belongs to
  Project Moon.

## Getting going

1. **Open Limbus once and let its in-game download finish.** Most of the art arrives then, not through Steam.
2. **Unzip limbex anywhere and run `limbex.exe`.** Windows may say "Windows protected your PC": click **More info →
   Run anyway**. That warning appears because the app isn't code-signed yet.
3. **Wait for the first scan.** Categories light up one by one, and the tab you click is built first. That's a few
   minutes on a laptop, and later launches take about a second.
4. **Click a card to look at it:**
   - **ANIMATION** plays its skills;
   - the rows above the picture switch forms, weapons and endings;
   - audio plays with subtitles.
5. **Export what you picked:** select cards (double-click, space or ctrl+click), tick what you want, then press
   **EXPORT**. Animations come along as sprite sheets by default.

## Found a bug?

Tell us what you clicked and what happened, and attach `backend.log` from the data folder above. A screenshot helps
too. If the window froze or closed, mention roughly when.

## Rough edges (known)

- **Big animation previews can be slow:** large enemies take up to 20–30 s on a laptop the first time. After that
  they're cached.
- **Spine rigs keep the game's animation names** (`Default` = idle, `S1`, `S2`…). If your mod expects other names
  (Slay the Spire 2 has its own), rename them in Spine for now. Tell us which names you need.
- **Spine rigs are for Identities only** for now: enemies and E.G.O get sprite sheets and Godot files, not rigs yet.
- **Frame-by-frame PNGs add up fast:** a long skill is hundreds of frames, so sheets are the default.
- **0.5.2 is Windows only;** on Linux, use 0.5.1 for now.
- **New icons can lack names for a while:** a patch sometimes ships icons before their text, so you'll see an
  internal key like `DrunkTeacher` instead.
- **Linux:** the build works, but the 0.5.1 window hasn't had much hands-on testing yet.
- **Low memory:** on a 16 GB PC with lots of other things open, previews may say they're waiting for memory, and
  exports go slower rather than crash.
