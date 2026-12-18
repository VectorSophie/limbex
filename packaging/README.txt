limbex — browse and export Limbus Company art, animations and audio from your own game install
================================================================================================

Before you start: run Limbus Company once and let its in-game download finish. Most of the art is downloaded by
the game itself, not by Steam.

QUICK GUIDE
-----------

1. Unzip this folder anywhere you like (Korean or Japanese folder names are fine). Keep the files together;
   nothing gets installed.

2. Run limbex.exe (Windows) or ./limbex (Linux).

3. Wait for the first read of your game. limbex finds Limbus Company through Steam and reads its files once:
   about 4 minutes on a 4-core laptop, about a minute on a fast desktop. Later launches take seconds and pick up
   game updates by themselves. If it can't find the game, it says so and lets you choose the folder
   (Steam: right-click Limbus Company > Manage > Browse local files).

4. Pick an Identity or E.G.O. Use the tabs at the top, click a sinner's name to filter (ctrl+click for several),
   or press / and type a name in English, Korean or Japanese. Click a card to open it on the right.

5. Look at what it has:
     ART        the card art (UT1 / UT3 for identities, AWAKEN / CORROSION for E.G.O)
     SPRITES    the individual images the current animation uses
     ANIMATION  the battle animations. Pick a skill; if it has a form, weapon, bullet or ending, a row above the
                stage lets you choose. Space pauses, the bar scrubs, LOOP and 0.25x-2x set playback.
   "Effects not drawn: sprites only" means the animation also has particle effects, which limbex lists and can
   export as data but doesn't draw.

6. Choose what to export.
     - Select cards: double-click, space or ctrl+click (shift for a range, ctrl+A for all, esc to clear).
     - Tick what you want in the bottom bar (battle sprites, portraits, Spine, animations...).
     - "···" next to EXPORT has the formats: Folder or ZIP, original Spine .json or converted .skel,
       animation frame rate / size / PNG frames, sprite sheet, WebP or GIF.
     - Press EXPORT.
   For a single animation, use EXPORT THIS (exactly what's on screen) or EXPORT ACTION (every variant of that
   skill) above the stage; the number of frames is shown before anything is written.

7. Find your files. They go to your Desktop, in LimbusExtract, unless you chose another folder (click the path in
   the bottom bar, or SETTINGS). After an export an "open" button appears bottom left. limbex-manifest.json in
   the export lists where every file came from.

SPINE FILES (skeleton, atlas, textures)
---------------------------------------

A Spine animation is three things that only work together:
  name.json (or name.skel)  the skeleton: bones, attachments, animations
  name.atlas                where each attachment's picture sits on the texture pages
  name.png, name_2.png ...  the texture pages

Spine runtimes (Godot, Unity, game mods) match a skeleton with its atlas by file name. The game itself matches
them differently, so limbex renames each skeleton after the atlas the game actually uses with it and checks that
every picture the skeleton needs is in that atlas. Keep the three together and load the .json/.skel with the
.atlas of the same name; pairing a skeleton with another rig's atlas (for example an illustration skeleton with
the battle "idle" atlas) fails with errors like "Error reading attachment".

Battle (SD) and illustration rigs are in separate folders (spine/sd, spine/illustration). Characters the game
draws from several stacked skeletons are combined into one; the game's separate layers are kept in spine/layers.

Converting to .skel (Spine 4.2.11, used by Slay the Spire 2 and newer runtimes) needs SpineSkeletonDataConverter
by wang606. It is free for personal, non-commercial use (PolyForm Noncommercial) and not included; the first time
you choose .skel, limbex offers to download the author's release (its checksum is verified) or lets you pick a copy.
Without it you still get the game's original .json files.

MORE
----

  SETTINGS   folders (game, game data, output), language, cache, performance, Spine converter, rescan
  F1         diagnostics; ctrl+C copies a report to send with a bug report
  limbex-cli.cmd (Windows) / ./limbex-cli (Linux)   command-line exporter for identities (--help)

limbex keeps its index, previews and settings in %LOCALAPPDATA%\limbex (Windows) or ~/.cache/limbex (Linux).
An empty file named portable.txt next to the executable keeps everything in a "data" folder here instead.
Deleting that folder resets limbex; the game's files are never changed. limbex needs no internet, except the
optional converter download.

limbex contains no game data: it reads your installed copy. Exports are for your personal use; the art, audio and
text belong to Project Moon. limbex is not affiliated with Project Moon. limbex's own code is MIT-licensed
(LICENSE); bundled components keep their own licences (THIRD_PARTY_NOTICES.md).

Documentation: https://github.com/VectorSophie/limbex
