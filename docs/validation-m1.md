# Milestone 1 validation: identities, end to end

Status on 2026-12-15, branch `app-m1`. This report separates what was **verified** (run and checked) from what is
only **implemented**. A Windows executable compiling is not counted as Windows support. As of this writing the
Windows build has not been compiled at all: no MSVC or MinGW toolchain is available here. CI runs it on the first push.

## Test results

| Suite | Where | Result |
|---|---|---|
| Unit (`pytest`, game tests deselected) | Linux, Python 3.11 dev venv (79 passed); a fresh 3.12 venv earlier in the milestone (74 of 74 then) | 79 passed |
| Game regressions (`pytest -m game`, your own install) | Linux, real Limbus Company install | 26 passed in 1:55 |
| Frontend selftest (`limbex --selftest`: hello, protocol, crash → restart, shutdown) | Linux, dev build and unpacked package | ok |
| Package smoke (`packaging/smoke.py`: imports without FMOD, vgmstream, spawn worker, stdin EOF kills it) | Linux, unpacked package | ok |
| GUI end to end, real X input via XTest on Xvfb, ASan build | Linux | ok, no ASan reports |
| CI workflow (`.github/workflows/build.yml`) | GitHub Actions, Linux + Windows | **written, not yet run**: needs a push |

The game suite covers the regressions the spec names: Hanafuda's partner sprites are references, not owned;
Cassetti's clips come through Hanafuda; Le Rouge; Ricardo Heathcliff's poses; every Spine skeleton converts and its
`.skel` reads back. It also checks:

- every clip's sprites are exported;
- no sprite is owned by two identities;
- atlas pages exist;
- the cut-in by reference (2080121 = 26 files);
- all 211 identities have poses;
- vgmstream lists 253 streams in a bank and decodes one.

## What is verified where

| Area | Verified on Linux | Verified on Windows CI (smoke only) | Implemented, unverified |
|---|---|---|---|
| Frontend: game-skinned main screen, export bar, options popup, settings, consent, F1 diagnostics, first launch | Screenshots + real input on Xvfb: filters, ctrl+A, esc, space/arrows, search, resize, popups, EN/KR/JP | — | Rendering on a real Windows desktop |
| Fonts: game Mikodacs/Pretendard/HigashiOme from the install, OFL fallback before indexing, glyphs baked on demand | KR + JP screens render, including sinner/season/association names from the game's own JP tables | — | — |
| IPC protocol v1: request ids, events, progress, cancel, errors | Unit tests + selftest | pending first run (selftest) | — |
| Backend recovery (crash → restart, at most once per 30 s) | selftest | pending first run (selftest) | — |
| No process outlives limbex | Linux: PR_SET_PDEATHSIG + stdin EOF; smoke shows the worker gone after EOF | pending first run: EOF path + "no packaged python.exe left" | Windows Job Object (KILL_ON_JOB_CLOSE) when the frontend is killed hard: not exercised by any test |
| Multiprocessing under the bundled runtime | Packaged Linux runtime: spawn workers, byte-identical output to dev | pending first run: embeddable CPython `._pth` + spawn worker | — |
| Portable package | Linux tarball unpacked into a Korean-named folder, clean env, planted `json.py` in cwd → selftest + smoke ok | Windows ZIP assembled here from the pinned downloads with a placeholder exe; real build pending | Running on a Windows machine without Python installed |
| Unicode paths | Korean output folder (export), Korean package path, Korean cache folder (`cache.move` test) | pending first run: package unpacked to `한글 경로` | — |
| Folder dialogs | zenity/kdialog code path | — | Windows `IFileOpenDialog`; Linux without zenity/kdialog keeps the old value |
| Korean input | Committed text arrives via GetCharPressed | — | IME composition is not displayed while typing (GLFW has no preedit); not tried with a real IME |
| HiDPI | — | — | `FLAG_WINDOW_HIGHDPI` + fonts baked at `GetWindowScaleDPI`: no HiDPI display tested |
| First launch: progressive index, real progress, "fix it" when the game isn't found | Real cold index with live counts; game-not-found screen (demo state) | — | Steam-library detection on Windows |
| Previews: on-demand thumbnails/animation, prefetch, persistent cache | Screens + unit tests | — | — |
| Incremental updates: only changed bundles reindex, previews invalidated by bundle signature | Unit tests; real rescans report 0 changed (1.0–1.3 s) | — | A real game update |
| Cache management: sizes, clear previews, move (applies on restart) | Backend unit tests | — | The Settings flow clicked end to end |
| Export: folder / ZIP / tar.gz, merged, layouts, collisions, manifest, cancel | Unit tests; real ZIP of 3 identities from the GUI (857 files + manifest); cancel removes staging in 2.3 s | — | Presets UI clicked end to end |
| Spine converter: consent, pinned download + sha256, manual pick | Consent and checksum rules with a fake server; conversion with the source-built converter (game suite) | — | The real pinned download through the GUI |
| Audio via vgmstream | Game suite (list + decode). Identities don't export voice yet | — | — |
| No Project Moon assets in the repo or packages | `git ls-files`: 93 files, no images, fonts, audio, bundles or binaries; package build refuses forbidden names (test) | ZIP checked by the same build rule | — |

## Benchmarks

Machine: 128 logical CPUs, 251 GB RAM, game on local disk. "Peak" is the PSS of the backend's whole process tree,
sampled every 0.2 s; "anon" is the part that isn't file-backed (it can't be reclaimed). Run with
`tools/bench.py`. "packaged" = the Linux tarball's bundled interpreter.

### Index (fresh app dir), auto workers

| runtime | run | wall s | peak PSS MB | peak anon MB |
|---|---|---|---|---|
| dev | cold index, 1,678 bundles | 39.6 | 43,078 | 43,068 |
| dev | warm rescan, 0 changed | 1.3 | 782 | 778 |
| packaged | cold index | 39.5 | 42,917 | 42,903 |
| packaged | warm rescan | 1.2 | 1,189 | 1,175 |

### One sinner (Ishmael, 17 identities, folder, original formats): 4,607 files, 852 MB written, 0 failed

| workers | budget MB | dev wall s | dev peak MB | packaged wall s | packaged peak MB |
|---|---|---|---|---|---|
| 2 | 8,000 | 53.5 | 5,759 | 53.6 | 5,249 |
| 2 | 16,000 | 53.6 | 5,798 | 53.6 | 5,262 |
| 4 | 8,000 | 35.6 | 7,254 | 35.6 | 6,614 |
| 4 | 16,000 | 28.7 | 9,547 | 28.8 | 9,082 |
| 8 | 8,000 | 35.7 | 6,532 | 35.8 | 6,044 |
| 8 | 16,000 | 20.6 | 9,430 | 20.8 | 9,419 |
| auto (127) | 8,000 | 35.8 | 5,806 | 35.6 | 6,171 |
| auto (127) | 16,000 | 20.6 | 9,495 | 20.8 | 9,532 |

Cold (first export after indexing) and warm runs were within 1 %, so only warm runs are listed. The game files
sit in the OS page cache after indexing either way.

### All 211 identities at defaults (auto workers, auto budget = 60 % of available memory, about 100 GB here)

| runtime | wall s | peak PSS MB | files | MB written | failed |
|---|---|---|---|---|---|
| dev | 60.0 | 61,698 | 63,073 | 10,169 | 0 |
| packaged | 63.1 | 60,062 | 63,073 | 10,169 | 0 |

Packaged and dev produce byte-identical files (Ishmael, 4,606 files, sha256 compared).

### What the benchmarks found and fixed

The first round of benchmarks showed that the memory budget didn't hold. With an 8,000 MB budget, peaks were
9.9 GB at 4 workers, 15.3 GB at 8 and 16.6 GB with auto workers. Cold indexing used 88 GB, with no budget at all.
There were two causes:

1. **Workers kept their last unit's memory.** UnityPy's loaded environment lives in reference cycles, so a reused
   worker held its peak until the cycle collector happened to run. Measured: 2,479 MB after a Hanafuda unit, 199 MB
   after `gc.collect()`, 115 MB after `malloc_trim`. Workers and index processes now do both after every unit.
2. **The estimate ignored dependency bundles.** Hanafuda's 19 MB bundle pulls in a 160.5 MB dependency; it was
   estimated at 645 MB and peaked at 2,477 MB. The index now records each bundle's direct external references.
   The estimate is `95 + 29 × bundle MB + 12 × direct-dependency MB`, which comes out 1.0–1.4× the measured peak
   for heavy units. Following the whole dependency chain overestimated by 2–6×, so only direct references count.
   Index concurrency is now capped by the budget (700 MB per process; about 340 MB measured after the fix).

The cost: at a tight budget, exports are slower than before, because before they simply overshot.

Two problems that would have shipped were found only by running the packaged backend; the dev venv hid both:

- UnityPy imports FMOD eagerly, so every texture failed without it.
- A dependency (`archspec`) was missing.

## Not verified, in order of risk

1. Anything on Windows beyond what the CI smoke will cover once pushed. That includes the GUI, folder dialog,
   Steam detection, the Job Object kill-on-close path, and running without a system Python.
2. A real game update going through incremental reindexing.
3. HiDPI displays, and a real Korean/Japanese IME.
4. Memory behaviour on small machines, such as 8–16 GB laptops. The budget logic is unit-tested and held on this
   machine at 8 and 16 GB budgets, but it hasn't been run on such a machine.
5. The real converter download through the GUI consent flow.
