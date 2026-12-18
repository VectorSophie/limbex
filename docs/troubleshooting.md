# Troubleshooting

Press **F1** in the window for diagnostics (paths, detected Steam, the backend's state, memory budget); ctrl+C copies
a report to attach to a bug report. The backend's log is `backend.log` in the data folder
([where](configuration.md#where-limbex-keeps-its-data)).

**"Limbus Company wasn't found."** Choose the game folder on that screen or in SETTINGS → GAME. In Steam:
right-click Limbus Company → Manage → Browse local files.

**"Game data folder not found" or very few cards.** The download cache is missing or incomplete: start the game
once and let it finish downloading, then SETTINGS → Rescan. On Linux with Proton the cache is inside the prefix
(`compatdata/1973530/…`); choose it in SETTINGS if it isn't found.

**Cards are missing after a game update.** limbex rescans changed bundles at start; SETTINGS → Rescan forces it.
If a bundle couldn't be read, F1 lists it.

**An animation looks incomplete.** If the stage says "Effects not drawn: sprites only", the missing part is a
particle effect, which limbex doesn't render (its data can be exported with "Particle data"). Otherwise press `i`
to see the internal names and report the identity, action and variant.

**Two variants look identical.** Some branches differ only in timing events (a knockback) or effects, which aren't
drawn; `animation.json` lists the differences. Values marked "(muted)" may be unused takes.

**Export reports `spine_incomplete`.** A skeleton's atlas lacks regions or pages a runtime would need. The rest of
the export is written; the report names the skeleton and what's missing. Please report it with the identity id.

**`.skel` isn't offered / conversion fails.** The converter isn't installed: SETTINGS → SPINE CONVERTER → Get…
(Windows) or Pick…. On Linux build it from the submodule (`tools/SpineSkeletonDataConverter`, needs CMake and a C++
compiler) or pick a binary.

**Out of memory / the machine slows down.** Lower SETTINGS → PERFORMANCE → Memory. limbex keeps its total work
under that budget; a single very large unit runs alone and says so if it can't fit.

**The window is too large or too small, or clicks land in the wrong place.** The interface follows the monitor's
scale and re-scales when moved between monitors. Override with `LIMBEX_UI_SCALE=1.25` (or any factor), or open
on a given monitor with `LIMBEX_MONITOR=1`.

**Korean or Japanese text shows boxes.** The game's fonts are copied from your install after the first index;
until then a built-in font covers Korean and Latin. If they never appear, check F1 for the interface resources
status and rescan.

**A process stays behind after closing limbex.** It shouldn't: workers watch their parent and exit within a
second. If you see one, please report the platform and what was running.

**Resetting.** Close limbex and delete the data folder. Nothing else is stored; the game's files are never
modified.
