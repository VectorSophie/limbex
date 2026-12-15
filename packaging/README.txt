limbex — browse and export Limbus Company identities from your own game install
================================================================================

Start: run limbex.exe (Windows) or ./limbex (Linux). Nothing to install; keep the folder together.

First launch: limbex finds Limbus Company (Steam), then reads your game's files once. That takes a minute or two;
later launches take seconds and pick up game updates by themselves. If it can't find the game, it says why and
lets you pick the folder.

Using it:
  - click sinner names to filter (ctrl+click for several), group by season / association / trait, / to search
  - click a card to inspect it; double-click, space or ctrl+click to select; shift for ranges; ctrl+A; esc clears
  - EXPORT writes the selection to the output folder; "···" beside it has every option and presets
  - SETTINGS: output folder, language (English / 한국어 / 日本語), cache, performance, Spine converter, rescan
  - F1: diagnostics. ctrl+C there copies a report for bug reports.

limbex contains no game data: it reads your installed copy. Exports are for your personal use; the art, audio and
text belong to Project Moon.

Converting Spine animations to .skel needs SpineSkeletonDataConverter (PolyForm Noncommercial). It isn't
included; limbex offers to download the author's pinned release (checksum-verified) when you first ask for .skel.

limbex keeps its index, previews and settings in %LOCALAPPDATA%\limbex (Windows) or ~/.cache/limbex (Linux);
Settings can move it. Deleting that folder resets limbex; nothing else is stored.
