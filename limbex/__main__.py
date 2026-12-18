"""limbex: extract a Limbus Company sinner's art, animations and voice from your own game install.
Run with no arguments for a guided setup, or see  python -m limbex --help."""
import argparse
import functools
import os
import shutil
import subprocess
import sys
from multiprocessing import Pool, freeze_support
from pathlib import Path

from . import extras, identities, index, paths, spine, ui, unity, voice
from .backend.lifetime import worker_init
from .sinners import SINNERS, pick

STEPS = ("art", "voice", "skel", "ui")
DEFAULT_STEPS = ("art", "voice", "skel")  # "ui" (shared 9k-sprite UI kit) only when asked for
GB = 1024 ** 3


def log(msg=""):
    print(msg, flush=True)


def make_ask(assume_yes):
    def ask(q):
        if assume_yes:
            return True
        return input(f"{q} [Y/n] ").strip().lower() in ("", "y", "yes")
    return ask


def locate(kind, found, check, hint, interactive):
    """Auto-detected path, else let the user paste one (3 tries)."""
    if found:
        log(f"  {kind}: {found}")
        return Path(found)
    log(f"  Couldn't find the {kind} automatically.\n  {hint}")
    for _ in range(3 if interactive else 0):
        p = input(f"  Paste the {kind} folder (or Enter to give up): ").strip().strip('"')
        if not p:
            break
        if check(p):
            return Path(p)
        log("  That folder doesn't look right, try again.")
    sys.exit(f"No {kind} folder. Run again with --{kind} <folder>, or see README.md > 'If it can't find your game'.")


def main():
    import multiprocessing
    multiprocessing.set_start_method("spawn", force=True)  # same behaviour on every OS
    freeze_support()
    ap = argparse.ArgumentParser(prog="limbex", description=__doc__)
    ap.add_argument("sinners", nargs="?", help="ishmael, 8, 'ishmael,faust' or all (asks if left out)")
    ap.add_argument("--game", help="Limbus Company install folder (has LimbusCompany_Data inside)")
    ap.add_argument("--cache", help="download cache folder ...\\LocalLow\\Unity\\ProjectMoon_LimbusCompany")
    ap.add_argument("--out", help=f"output folder (default {paths.default_output()})")
    ap.add_argument("--only", help="comma list of steps: " + ",".join(STEPS) + " (default: " + ",".join(DEFAULT_STEPS) + ")")
    ap.add_argument("--ui-kit", action="store_true", help="also export the shared UI kit (status icons, sins, damage types; ~9k sprites)")
    ap.add_argument("--png", default="fast", choices=tuple(unity.PNG_LEVELS), help="PNG compression, all lossless (default fast)")
    ap.add_argument("--lang", default="en", choices=("en", "kr", "jp"), help="story subtitle language")
    ap.add_argument("--zip", action="store_true", help="also zip each sinner's folder")
    ap.add_argument("--jobs", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 1)), help="parallel workers")
    ap.add_argument("-y", "--yes", action="store_true", help="don't ask, answer yes")
    a = ap.parse_args()
    interactive = sys.stdin.isatty() and not a.yes
    ask = make_ask(not interactive)
    steps = set(DEFAULT_STEPS if not a.only else a.only.split(",")) | ({"ui"} if a.ui_kit else set())
    if steps - set(STEPS):
        sys.exit(f"unknown step(s): {', '.join(steps - set(STEPS))}")

    log("limbex - Limbus Company sinner extractor (for personal use; don't share the extracted files)\n")
    log("Looking for your game...")
    game = locate("game", a.game if a.game and paths.game_ok(a.game) else paths.find_game(), paths.game_ok,
                  "In Steam: right-click Limbus Company > Manage > Browse local files, and copy that folder's path.",
                  interactive)
    cache = locate("cache", a.cache if a.cache and paths.cache_ok(a.cache) else paths.find_cache(game), paths.cache_ok,
                   "It's usually C:\\Users\\<you>\\AppData\\LocalLow\\Unity\\ProjectMoon_LimbusCompany. "
                   "Open the game once and let it finish downloading first.", interactive)
    out = Path(a.out) if a.out else paths.default_output()
    out.mkdir(parents=True, exist_ok=True)
    log(f"  output: {out}\n")

    if a.sinners:
        chosen = pick(a.sinners)
    elif interactive:
        log("Which sinner?")
        for s in SINNERS:
            log(f"  {int(s.nn):>2}. {s.name}")
        while True:
            try:
                chosen = pick(input("Number or name (several: 8,2 - everyone: all): "))
                if chosen:
                    break
            except ValueError as e:
                log(f"  {e}")
    else:
        sys.exit("say which sinner, e.g.  limbex ishmael")
    free = shutil.disk_usage(out).free
    need = 4 * GB * len(chosen)
    if free < need and not ask(f"Only {free // GB} GB free in {out}; about {need // GB} GB is needed. Continue anyway?"):
        sys.exit(1)

    gd = paths.game_data(game)
    version = unity.set_unity_version(gd)
    rows, cab_map = index.build(cache, out, version, a.jobs, log)
    unity.use_cab_map(cab_map, version, a.png)
    init = (unity.use_cab_map, (cab_map, version, a.png))
    pool = lambda: Pool(a.jobs, initializer=worker_init, initargs=init)  # noqa: E731

    if "ui" in steps:
        log("Exporting the shared UI kit (status icons, sins, damage types)...")
        n = ui.export(gd, rows, out / "_shared" / "ui_kit", a.jobs, init)
        log(f"  {n} sprites -> {out / '_shared' / 'ui_kit'}")

    conv = None
    if "skel" in steps:
        conv = spine.get_converter(ask, log)
        if not conv:
            log("  (skipping .skel files; the Spine .json files are still exported)")

    clips = effects = None
    for s in chosen:
        d = out / s.name.replace(" ", "")
        log(f"\n== {s.name} -> {d}")
        if "art" in steps:
            for sub in ("identities", "ego", "effects", "status_icons", "art"):  # regenerated: avoid _<id> duplicates
                shutil.rmtree(d / sub, ignore_errors=True)
            jobs = identities.plan(rows, s)
            log(f"  {len(jobs)} identities...")
            with pool() as p:
                for folder, n in p.imap_unordered(functools.partial(identities.export_one, out=str(d / "identities")), jobs):
                    log(f"    {folder}: {n.get('poses', 0)} poses, {n.get('skill_icons', 0)} skill icons"
                        + (f", {n['failed']} failed" if n.get("failed") else ""))
            whole, loose = extras.plan(rows, s, {j["bundle"] for j in jobs})
            log(f"  E.G.O, effects and art ({len(whole)} scenes, {sum(map(len, dict(loose).values()))} loose images)...")
            with pool() as p:
                list(p.imap_unordered(functools.partial(extras.export_whole, out=str(d)), whole))
                list(p.imap_unordered(functools.partial(extras.export_loose, out=str(d)), loose))
            tex = {}
            for b, pid, t, nm, c in rows:
                if t == "Texture2D":
                    tex.setdefault(nm, (b, pid))
            _, missing = identities.atlas_pages(str(d), tex.get)
            if missing:
                log(f"  note: {missing} Spine texture pages weren't found in your cache")
        if "voice" in steps:
            banks = paths.bank_dirs(game)
            if not banks:
                log("  no sound banks found, skipping voice")
            else:
                clips = clips or voice.clip_index(banks, out, a.jobs, log)
                bj = voice.battle_jobs(clips, s, str(d))
                n = voice.run(bj, a.jobs)
                log(f"  {sum(len(w) for _, w in bj)} battle/lobby voice lines and sound effects ({n} new)")
                effects = effects if effects is not None else voice.story_effects(rows)
                sj, nlines, gone = voice.story_jobs(clips, effects, paths.localize_dir(game), s, str(d), a.lang)
                n = voice.run(sj, a.jobs)
                log(f"  {sum(len(w) for _, w in sj)} story voice lines + transcript.tsv ({n} new)"
                    + (f", {gone} not in your game files" if gone else ""))
        if conv:
            ok, fixed, bad = spine.convert_tree(conv, str(d))
            log(f"  {ok} Spine animations -> .skel (4.2.11)" + (f", {bad} failed" if bad else ""))
        (d / "README.txt").write_text(README, encoding="utf-8")
        if a.zip:
            z = shutil.make_archive(str(d), "zip", d.parent, d.name)
            log(f"  zipped: {z}")

    log(f"\nDone. Everything is in {out}")
    if interactive and sys.platform == "win32":
        os.startfile(out)  # noqa: open the folder in Explorer
    elif interactive and sys.platform == "darwin":
        subprocess.run(["open", str(out)])


README = """Extracted with limbex from your own copy of Limbus Company. Project Moon's art and voice: personal use only,
don't redistribute.

identities/<id>_<name>/
  skill_icons/  256x256 skill icons, <identity id><skill no.>: 01-03 = S1-S3, 04 = defense, _4 = uptie-4 variant
  poses/        whole-body battle poses (idle, skill1_3, ...). Limbus animates by swapping these: use as frames.
  portraits/    identity art (<id>_normal / <id>_gacksung = uptie), profile and info portraits
  fx/           effect textures used by the skills
  clips/        Unity animation data (JSON): which pose shows when, how it moves
  spine/        Spine animations: .skel = binary Spine 4.2.11 (Slay the Spire 2), .json = the game's 4.0 original,
                + .atlas + its texture pages
  other/        other characters/things the game packed into the same file. Not this sinner.
ego/skill_icons/  E.G.O art (awaken/corrosion) - Limbus uses it as the E.G.O skill icon
ego/cutins/       E.G.O skill cut-in scenes: sprites, textures, clips, spine (may include shared backgrounds)
effects/          personal battle effects
status_icons/     their own status-effect icons
art/              story standing sprites (part sheets), CG, portraits, banners, skin previews
voice/battle/<id>/  battle and lobby voice lines (WAV). 1nnxx = identity, 2nnxx = E.G.O
voice/story/      voiced story lines + transcript.tsv (subtitle for each file)
sfx/              skill sound effects

../_shared/ui_kit/  all status-effect icons (Laceration = Bleed, Burst = Rupture, Vibration = Tremor, Breath = Poise)
                    and every base-game UI sprite (sins: Crimson=Wrath Scarlet=Lust Amber=Sloth Shamrock=Gluttony
                    Azure=Gloom Indigo=Pride Violet=Envy; Slash, Penetrate=Pierce, Hit=Blunt; coins)
"""

if __name__ == "__main__":
    main()
