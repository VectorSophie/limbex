# Performance

Measured numbers, the conditions they were measured under, and the changes that produced them. Two machines:

| Name | Hardware | OS |
|---|---|---|
| workstation | AMD EPYC 9554, 64 cores / 128 threads, 251 GB RAM, NVMe | Linux |
| laptop | Intel Core i5-1135G7, 4 cores / 8 threads, 16 GB RAM, SSD | Windows 11 |

The workstation is far faster than a typical user's machine; its numbers show how limbex scales and where memory
goes, not what to expect at home. The laptop numbers are the realistic ones.

**Memory figures differ by platform and aren't interchangeable.**

- **Linux (workstation):** "peak" is the proportional set size (PSS) of the backend's whole process tree, sampled
  every 0.2 s. Pages shared between processes are split among them, so shared libraries count once.
- **Windows (laptop):** "peak" is the tree's working set: each process's resident pages, shared ones counted in
  every process that maps them. It runs higher than PSS for the same work, so a Windows and a Linux figure only
  bound each other loosely. Private bytes (also recorded) exclude shared pages but include memory not currently
  resident.

## Interactive latency (0.5.x)

Measured with `LIMBEX_BENCH=<out.json>`: a scripted run of the real window that waits for a usable catalog, visits
every tab (switch, let thumbnails fill, scroll 120 frames, select three entries, reselect the first), then types a
search on the largest tab, recording interaction latency and frame times. `LIMBEX_TRACE=1` adds per-request queue
and run times to `trace.jsonl` in the app folder; `tools/bench_ui.py` drives the backend alone. Same game version,
same catalog, same preview cache, warm launch (the catalog was built before). Workstation under Xvfb (software
rendering; frame times capped at 16.7 ms by vsync), 2026-12-21:

| Interaction | Before (median / p95 / max) | After (median / p95 / max) |
|---|---|---|
| Launch to usable catalog | 1.6 s, then a 46 s entity rebuild in the background on every launch | 0.35 s; the update check takes 0.08 s |
| Tab switch (query to cards shown) | 476 / 633 ms | 77 / 229 ms |
| Selecting an entry: details | 117 / 383 / 695 ms | 33 / 33 / 44 ms (the request itself: 0.6 / 1.7 ms) |
| Selecting an entry: cached preview | 100 / 1,417 ms | 33 / 483 ms |
| Selecting an entry: uncached preview | 688 / 4,293 / 5,071 ms | 419 / 5,528 / 7,267 ms (cold builds: mostly bundle decompression) |
| Search keystroke | 116 / 409 ms | 67 / 108 ms |
| Worst frame while selecting | 193 ms | 66 ms |
| Texture work in the window thread per frame | 11 / 55 / 105 ms | 0 / 0 / 39 ms (one large upload) |
| Game-backed test suite | 43 min 28 s | 10 min 47 s (same 94 tests) |

What made the difference, in order of effect:

1. **A warm launch reuses the catalog.** Entities used to be rebuilt on every launch (46 s here, minutes on the
   laptop), competing with the window for the backend's interpreter lock. They're now rebuilt only when their
   inputs change (bundle signatures, the install's files, limbex's code), in a child process, in one transaction.
2. **The backend never parses a bundle.** Map thumbnails and assembled stills were built in request threads;
   UnityPy holds the interpreter lock while parsing, so an entity's details waited up to 5 s behind a thumbnail.
   Every preview build now runs in a preview worker, behind a priority queue that serves the selection first.
3. **Lean queries.** The grid's rows no longer carry (or parse) entity data; facet counts are grouped in SQL; an
   entity's facets come from an index instead of a scan of its whole category; out-of-order replies are dropped.
4. **The window thread only uploads textures.** PNG decoding moved to a thread; uploads stay within a frame budget.
5. **Smaller fixes the trace pointed at:** UnityPy imported on first use (0.5 s off the first replies), the subtitle
   index built once (four first requests each built it), quadratic card reconciliation, a frame-sampling scan in
   E.G.O previews, sprites decoded once per build (swarm mobs 7.9 s to 0.7 s).

**Trade-offs.** A real entity rebuild (first launch after an update or a limbex upgrade) takes 37 s here and holds
about 4.2 GB in its child process (the same work and memory as before, which the backend used to do in-process);
the budget reserves it. The catalog runs in write-ahead-log mode (two small side files). Uncached previews are still
bounded by bundle decompression and the reference walk: about 0.4 s median, several seconds for the largest
identities and E.G.O, shown with an elapsed-time note.

**Laptop (i5-1135G7, 16 GB, Windows 11), the portable packages, 2026-12-21.** `tools/bench_ui.py --packaged
--rescan` drives each package's own backend over its pipes, on identical copies of the laptop's catalog (brought to
the 0.5 categories once); "before" is the 0.5 development build before this work, "after" is 0.5.0rc1. The window
itself couldn't be measured over SSH (session 0 has no desktop to draw in), so these are backend and IPC times as
the window receives them; the window adds its own frame (16.7 ms) and, for the largest tabs, about 20 ms of JSON
parsing (measured on the workstation).

| Interaction | Before (median / p95 / max) | After (median / p95 / max) |
|---|---|---|
| Backend start to first catalog query answered | 2.47 s | 0.53–0.81 s |
| Launch rescan with nothing changed | 99.3 s (an entity rebuild, every launch) | 3.4 s (in the background) |
| Queries while that rescan runs | 105 ms / 3.7 s / 6.3 s | 17 / 294 / 294 ms |
| Entity details | 20–75 ms (a 20 ms floor on every request) | 2.6 / 3.5 ms |
| Tab query: identities / encounters / resources | 30 / 873 / 460 ms | 7 / 167 / 131 ms (going back to a tab: one frame, no query) |
| Search | 27 / 349 / 856 ms | 5 / 149 / 158 ms |
| Story thumbnail (uncached) | 3,944 / 4,533 ms | 54 / 487 ms |
| Uncached animation preview: identity / E.G.O / enemy (median) | 1.8 / 3.5 / 3.3 s | 1.6 / 3.5 / 3.3 s |
| Entity rebuild (first launch after an update), peak | — | 37–103 s, ~3.8 GB (child process) |

The laptop pointed at two things the workstation hid: a fixed 20 ms stdin poll (Windows reads the window's requests
by polling, because a pending read stalls worker start-up) under every request, now 2 ms while the window is
talking; and story thumbnails scanning every asset row with a leading-wildcard GLOB, now an index range. Uncached
animation previews didn't move on the laptop: they are bounded by bundle decompression and the reference walk, and
remain the slowest interaction (an elapsed-time note shows while one builds; selecting something else moves on).

## Updates, first launch and heavy jobs (0.5.1)

**Incremental updates** (`tools/bench_update.py`: shadow trees of symlinks over the real cache and install, one change
per scenario, the catalog copy updated each time; workstation, 2026-12-21). A full rebuild takes 36 s.

| Change | Bundles re-read | Categories rebuilt | Scan + rebuild |
|---|---|---|---|
| an identity's art bundle | 1 | none | 1.0 + 0.9 s |
| a static-data bundle repacked (content unchanged) | 1 | Story (other assets in it) | 1.1 + 13.6 s |
| a localization file (EN Enemies) | 0 | Enemies, Encounters | 0.1 + 13.2 s |
| a story dialogue file | 0 | Story | 0.1 + 10.7 s |
| a bundle removed (a battle map) | 0 | Backgrounds, Resources, Story | 0.2 + 12.6 s |
| a bundle added (a copy of an enemy's) | 1 | Enemies, Encounters, Story | 1.6 + 16.9 s |
| 50 random sprite bundles | 50 | 6 categories | 2.2 + 19.8 s |

Unaffected previews stay valid in every scenario. About 7 s of each rebuild is the event-facet pass (it reads the
stage tables); before 0.5.1 every change rebuilt everything (34–37 s).

**First launch** (workstation, empty data folder, the window's scripted run): the first category usable at 52 s, the
rest following to about 85 s; frames stayed at 16.7 ms (median, p95 and worst) throughout initialization. The bundle
index is the shared prerequisite (about 35 s here).

**First launch on the laptop** (0.5.1rc1 package, empty data folder, the machine in use with a browser open,
2026-12-21): the shared bundle index 142 s; Identities usable at 158 s, E.G.O, Enemies, Encounters and NPCs by 182 s,
Story, Backgrounds, Resources and Audio by 252 s; the interface art copied last, done at 300 s; free memory never
below 2.1 GB. Before 0.5.1 nothing was usable until the whole first launch ended. A warm launch on the same laptop:
first catalog answer 0.6 s, the update check 3.4 s in the background (queries during it: median 21 ms).

**During a large export** (every identity), window, workstation: frames median 16.7 / p95 16.7 / worst 64 ms (68 ms
without the export); details 33 ms either way; tab switch median 100 ms (89); search 86 ms (69). Backend requests:
the Encounters query 236 ms during the export, 134 ms without it (497 ms before exports moved to a child process).

**Verified:** cancelling an export stops its units at once and leaves no partial folder or processes; cancelling a
first-launch or update rebuild leaves the previous catalog intact; a damaged catalog is set aside and rebuilt; a
0.5.0 catalog rebuilds once, then goes incremental; the rebuild child peaks at 1.7 GB (reserved 2 GB; 4.3 GB before
tables were released once no category needs them).

**A real game update:** the 2026-12-17 patch (copied from the laptop's install onto the workstation's 2026-12-14
copy) re-read 65 bundles in 12.5 s and rebuilt 8 categories in 25.7 s; the catalog was identical, entry for entry
and facet for facet (21,784 / 42,151), to a fresh build of the patched install.

**The window on the laptop** (0.5.1 package, hidden window driven by `tools/bench_ui.py`, 16 GB with 6–7 GB free,
2026-12-24; a watchdog stops a run if free memory falls under 1 GB; none was stopped):

| | frames median / p95 / worst | details median / p95 | tab switch / revisit | search | free memory, lowest |
|---|---|---|---|---|---|
| warm launch | 16.7 / 17.0 / 200 ms | 33 / 50 ms | 150 / 34 ms | 200 ms | 4.6 GB |
| during a full identity export | 16.7 / 33 / 299 ms | 33 / 84 ms | 184 / 33 ms | 284 ms | — |
| 0.5.0 catalog, rebuilt at launch | 16.7 / 50 / 416 ms | 33 / 117 ms | 350 / 50 ms | 283 ms | 1.9 GB |

Before this pass the same runs were stopped by the watchdog (a preview worker reached 4.2 GB, an export 5.7 GB) and
search took 6–20 s (every catalog read waited behind one lock). A full identity export (default contents, 41,190
files, 8.4 GB) took 30 min on the laptop with at least 2.5 GB free; 109 s on the workstation. Cold animation
previews stay at 1–2 s median, worst cases 20–34 s (large enemy bundles, decompression-bound).

**Previews: structure-first loading was measured and not built.** With sprite decoding stubbed out, cold builds still
take 65–92 % of their time (unpacking the bundle, walking references, sampling sequences): it would save 8–35 % at the
cost of a two-step preview protocol. What was built instead: identical requests share one build, a bounded prefetch
a screen ahead of the scroll on a lower lane, and queued thumbnails the window stops wanting are dropped.

## Indexing

The first launch reads the metadata of all 1,678 bundles (18 GB of downloaded game data) and builds the
catalog.

| Version | Machine | Wall time | Peak memory | Notes |
|---|---|---|---|---|
| full loader, 127 processes | workstation | ~40 s | 43 GB | every bundle fully decompressed |
| metadata-only scan, 4 processes | workstation | 62 s | 1.3 GB | identical catalog (838,121 rows) |
| metadata-only scan, 8 processes | workstation | 32 s | 1.9 GB | |
| metadata-only scan, 8 GB cgroup limit | workstation | 67 s | 1.4 GB | budget-capped concurrency |
| 0.3.0 (index + all seven categories' entities) | workstation | 73 s | 1.5–1.6 GB | 2026-12-19, two runs; at most 8.1 cores busy, 5.0 on average |
| 0.3.0, warm rescan, nothing changed | workstation | 7 s | 1.1–1.4 GB | |
| 0.3.0, warm start (backend start to catalog ready) | workstation | 0.6 s | — | |
| 0.2 (identities + E.G.O) | laptop | 232 s | — | 2026-12-18, from the portable package |
| 0.3.0 (index + all seven categories' entities) | laptop | 200 s | 1.5 GB (working set) | 2026-12-19, portable package, idle machine; 4.4 cores busy on average |
| 0.3.0, warm rescan, nothing changed | laptop | 16 s | 1.6 GB | |
| 0.3.0, warm start (backend start to catalog ready) | laptop | 1.4 s | — | |

### What changed

**Metadata-only bundle scanning** (`limbex/bundlehead.py`). Opening a bundle with a general-purpose loader
decompresses all of it, including texture and audio data the index never reads. The scanner parses the bundle
header and block table itself and decompresses only the blocks holding serialized files. The worst bundle went
from 4.7 GB to about 0.3 GB to index, and total peak memory fell from 43 GB to under 2 GB. Anything the scanner
doesn't recognize falls back to the full loader, and a run over every bundle compared the two catalogs row for row.

**Fewer processes.** With per-process memory small, more than 8 scan processes mostly add start-up cost: each
spawned Python imports UnityPy and its native extensions. Indexing runs at most 8 processes, fewer if the memory
budget can't hold them.

The 0.3.0 cold index is slower than the scanner alone because it also builds the entities for every category
(static data, localization, prefab lookups for enemies, abnormalities, NPCs, story folders and 920 sound banks).

## Exporting

One sinner: Ishmael's 17 identities with the default contents (battle sprites, skill icons, portraits, SD and
illustration Spine), into a folder. Workstation, 2026-12-19, warm (the files were in the OS page cache after
indexing; cold runs were within 1 %).

| Workers | Budget | Wall time | Peak memory | Files | Written |
|---|---|---|---|---|---|
| 4 | 8 GB | 32.4 s | 6.3 GB | 2,706 | 484 MB |
| 8 | 8 GB | 31.9 s | 6.1 GB | 2,706 | 484 MB |
| auto (127) | 8 GB | 32.4 s | 6.3 GB | 2,706 | 484 MB |
| 4 | 16 GB | 24.1 s | 10.7 GB | 2,706 | 484 MB |
| 8 | 16 GB | 22.3 s | 10.5 GB | 2,706 | 484 MB |
| auto (127) | 16 GB | 22.4 s | 9.8 GB | 2,706 | 484 MB |

The budget, not the worker count, sets the pace: past 4–8 workers extra processes just wait for memory. The
peak stays under the budget in every row.

All 211 identities with the default contents (measured with the 0.2 export rules; auto workers, auto budget about
100 GB): 60 s, 61.7 GB peak, 63,073 files, 10.2 GB written, 0 failures. The portable package's bundled runtime
produced byte-identical files in 63 s.

### Laptop under load

A 0.3.0 run on the laptop (2026-12-19) was stopped after 21 minutes: the machine had 891 MB available with other
programs open. The automatic budget (60 % of available, 534 MB) was then charged again for the backend's and
window's own memory, which is already resident and so already excluded from "available"; nothing could ever be
admitted, and each unit waited and ran alone. Now limbex's resident memory is counted once, the budget is re-read
before each heavy job after idle preview workers are released, and a job that can't fit even its smallest step
pauses with a "Waiting for memory" message instead of crawling. The benchmark script refuses to run (preflight)
below 6 GB available or above 25 % CPU load.

### Laptop, idle (0.3.0)

Run 2026-12-19 from the portable package's runtime at below-normal priority, after the preflight passed (8.3 GB
available, CPU load 12 %; three Claude Code windows, VS Code and Dropbox open). Peak memory is the process tree's
working set (see above: not comparable one-to-one with the workstation's PSS).

That run reported a peak of 8.9 busy cores on a machine with 8 logical processors, which is impossible. Windows'
system CPU times advance in ~15.6 ms ticks, and the script took the peak over 0.2 s sampling windows, which that
granularity over-reads. The script now takes the busiest stretch of at least one second and caps it at the logical
CPU count (`tools/bench.py` `busy_cores`, `tests/test_bench.py`). The 0.3.0 peak is dropped from the table; the
average (4.4 cores over each run) is unaffected.

| Run | Wall time | Peak memory | Result |
|---|---|---|---|
| cold index | 200 s | 1.5 GB | 2,186 entities |
| warm rescan | 16 s | 1.6 GB | nothing changed |
| export one sinner (17 identities), cold | 86 s | 3.7 GB | 2,707 files, 618 MB, 0 failures |
| the same, warm | 88 s | 4.1 GB | identical output |
| interface resources, first launch | 51 s | 0.8 GB | game-skinned UI built once |
| first animation preview (10109) | 2.1 s | 0.7 GB | 13 clips |
| animation export (10109 S3, all variants) | 11 s | 1.4 GB | 135 frames, 0 failures |
| warm start to catalog ready | 1.4 s | | |
| data folder | | | catalog 315 MB, previews 3 MB, skin 8 MB |

On the laptop the export peaked at about half the available memory, under the automatic budget, and never had to
wait.

## Other measurements (workstation, 2026-12-19)

| Task | Wall time | Peak memory |
|---|---|---|
| copying the game's interface sprites and fonts (first launch) | 17 s | 0.9 GB |
| first animation preview of one identity (13 actions sampled) | 1.4 s | 0.7 GB |
| one skill, every variant, as PNG frames (135 frames, 11 MB) | 5.6 s | 1.3 GB |
| data folder after a cold index | catalog 294 MB, interface art 8 MB, previews grow with use | |

Portable packages: Windows 29.7 MB `.zip` (73.7 MB unpacked), Linux 83.2 MB `.tar.gz` (278 MB unpacked; the Linux
runtime is the full python-build-standalone distribution).

## Memory estimates

Every unit of work reserves its estimated peak before starting, from the ledger shared by the whole backend
([architecture.md](architecture.md#jobs-the-scheduler-and-the-memory-budget)). The first benchmarks showed the
budget didn't hold: with an 8 GB budget, peaks reached 9.9 GB at 4 workers, 15.3 GB at 8 and 16.6 GB with auto
workers. Two causes:

1. **Workers kept their last unit's memory.** UnityPy's loaded environment lives in reference cycles, so a reused
   worker held its peak until the cycle collector happened to run: 2,479 MB after a heavy unit, 199 MB after
   `gc.collect()`, 115 MB after `malloc_trim`. Workers now do both after every unit.
2. **Estimates ignored dependencies.** A 19 MB bundle that pulls in a 160 MB dependency was estimated at 645 MB and
   peaked at 2,477 MB. The index now records each bundle's direct external references, and the estimate is

   `95 MB + 29 × bundle MB + 12 × direct-dependency MB`

   which lands at 1.0–1.4× the measured peak for heavy units. Following the whole dependency chain overestimated
   by 2–6×, so only direct references count.

The cost of holding the budget: at a tight budget, exports are slower than they were when they simply overshot.

Fixed reservations: backend 800 MB (745 MB measured), window 250 MB, each of the two preview workers 900 MB
(660–1,083 MB measured holding bundles). Preview workers exit after 90 s idle and give their reservation back. A
unit larger than the whole budget runs alone if the machine's free memory covers it, else fails with how much it
needs; a run starved by other jobs' reservations starts its smallest unit alone after a few seconds rather than
waiting forever.

## Previews and animation exports

Thumbnails are generated on demand by the two warm preview workers and cached; opening an identity's animations
the first time takes 1–5 s on the workstation (decoding its bundle and sampling every sequence), later opens read
the cache. An animation export renders frames one at a time, so memory doesn't grow with length; the inspector
shows the frame count before you start (a whole E.G.O action with every variant can be several thousand frames).

## PNG compression

All three settings are lossless (zlib levels 1, 6 and 9). `fast` is about 3× quicker than `balanced` and its
files are about 19 % larger; `small` is slower again. Exports default to `fast` because writing is usually the
bottleneck after decoding.

## Reproducing

```sh
# index from scratch, then export one sinner at several worker counts and budgets
python tools/bench.py --game "<install>" --cache "<download cache>" --scope sinner \
       --workers 4,8,auto --budget 8000,16000 --runtime dev --out results.md

# the same against an unpacked portable package's runtime, plus warm start, cache sizes and an animation export
python tools/bench.py --game ... --cache ... --scope sinner --runtime packaged --extras
```

`--scope one` exports a single identity, `--scope all` every identity. A preflight records the machine and refuses to
start below `--min-free-mb` (default 6000) available or above `--max-load` (default 0.25) CPU load. Memory is the process tree's PSS on Linux
and its working set / private bytes on Windows; busy cores come from the tree's CPU time on Linux and from
system-wide CPU time on Windows (which keeps no CPU time for exited child processes), peaks over windows of at least
one second, capped at the logical CPU count. The script drives the backend over its
protocol exactly as the window does, with a fresh data folder for the cold run, and writes a table like the ones
above. It reads your install and writes only to a temporary folder.

To cap memory the way a small machine would on Linux: `systemd-run --user --scope -p MemoryMax=8G python tools/bench.py …`
(limbex reads cgroup v2 limits as available memory).
