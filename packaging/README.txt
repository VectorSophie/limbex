limbex — browse and export Limbus Company art, animations and audio from your own game install
================================================================================================

Start: run limbex.exe (Windows) or ./limbex (Linux). Nothing to install; keep the folder together.

Before the first launch, start Limbus Company once and let it finish its in-game download.

First launch: limbex finds the game (Steam), then reads your game's files once: about a minute on a desktop, a few
on a laptop. Later launches take seconds and pick up game updates by themselves. If it can't find the game, it
says why and lets you choose the folder (also in SETTINGS > GAME).

Using it:
  - tabs at the top: Identities, E.G.O, and experimental Enemies, Abnormalities, NPCs, Story, Audio
  - click filter values (ctrl+click for several), group by the row below, / to search (English, 한국어, 日本語)
  - click a card to inspect it; ANIMATION plays its skills, rows above the stage pick form and variant
  - double-click, space or ctrl+click to select; shift for ranges; ctrl+A; esc clears
  - EXPORT writes the selection; "···" beside it has every option and presets
  - EXPORT THIS / EXPORT ACTION in the inspector save one animation or all variants of one skill
  - SETTINGS: folders, language, cache, performance, Spine converter, rescan
  - F1: diagnostics. ctrl+C there copies a report for bug reports.

Command line: limbex-cli.cmd (Windows) or ./limbex-cli (Linux) exports identities without the window;
run it with --help.

limbex keeps its index, previews and settings in %LOCALAPPDATA%\limbex (Windows) or ~/.cache/limbex (Linux).
Put an empty file named portable.txt next to the executable to keep everything in a "data" folder here instead.
Deleting that folder resets limbex; the game's files are never modified.

Converting Spine animations to .skel needs SpineSkeletonDataConverter (PolyForm Noncommercial). It isn't
included; limbex offers to download the author's pinned release (checksum-verified) when you first ask for .skel.
That download is the only network access limbex makes.

limbex contains no game data: it reads your installed copy. Exports are for your personal use; the art, audio and
text belong to Project Moon. limbex is not affiliated with Project Moon.

Documentation: https://github.com/VectorSophie/limbex
