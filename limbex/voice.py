"""Voice lines and sound effects from the game's FMOD banks.
battle/lobby lines: clip names carry the identity/E.G.O id (battle_s1_10808_1_2, smalltalk_10803_5, ...)
story lines: clip ids come from Story/Effect/<story>.json in the cache; the speaker from Localize/<lang>/StoryData."""
import json
import os
import re
import subprocess
from multiprocessing import Pool
from pathlib import Path

from . import deps, unity
from .backend.lifetime import worker_init

_SYS = None


def list_bank(bank):
    """Clip names in an FMOD bank, in vgmstream subsong order (subsong n = names[n-1])."""
    r = subprocess.run([deps.vgmstream(), "-I", "-m", "-S", "0", bank], capture_output=True, text=True, encoding="utf-8")
    return [json.loads(line)["streamInfo"]["name"] for line in r.stdout.splitlines() if line.startswith("{")]


def decode(bank, index, dst):
    """One clip -> .wav, played once (no loop/fade)."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part.wav"
    subprocess.run([deps.vgmstream(), "-i", "-s", str(index), "-o", tmp, bank], capture_output=True, check=True)
    os.replace(tmp, dst)


# shortcut: FMOD fallback for CLI users without vgmstream (fmod extra); misses ~1,600 clips, delete once packages ship vgmstream
def _system():
    global _SYS
    from fmod_toolkit.fmod import get_pyfmodex_system_instance  # first: points pyfmodex at libfmod
    import pyfmodex
    if _SYS is None:
        _SYS = get_pyfmodex_system_instance(2, pyfmodex.flags.INIT_FLAGS.NORMAL)[0]
    return _SYS


def _open(bank):
    import pyfmodex
    b = Path(bank).read_bytes()
    i = b.find(b"FSB5")
    if i < 0:
        return None
    raw = b[i:]
    sys_ = _system()
    return sys_.create_sound(raw, pyfmodex.flags.MODE.OPENMEMORY | pyfmodex.flags.MODE.CREATESAMPLE,
                             exinfo=pyfmodex.structure_declarations.CREATESOUNDEXINFO(length=len(raw)))


def _name(sub):
    n = sub.name
    return n.decode(errors="replace") if isinstance(n, bytes) else str(n)


def fmod_available():
    """The real fmod_toolkit (the optional fmod extra), not limbex's stand-in."""
    import importlib.util
    import sys
    m = sys.modules.get("fmod_toolkit")
    return not getattr(m, "LIMBEX_STANDIN", False) and importlib.util.find_spec("fmod_toolkit") is not None


def _list(bank):
    """-> (bank, names, error or None)."""
    try:
        if deps.vgmstream():
            return bank, list_bank(bank), None
        s = _open(bank)
        if s is None:
            return bank, [], None  # no FSB5 sound data: a bank of events only
        names = [_name(s.get_subsound(k)) for k in range(s.num_subsounds)]
        s.release()
        return bank, names, None
    except Exception as e:
        return bank, [], f"{type(e).__name__}: {e}"


def clip_index(bank_dirs, out_dir, procs, log=print):
    """{bank path: [clip names]}, cached in <out>/.index/clips.json once every bank was read."""
    if not deps.vgmstream() and not fmod_available():
        raise RuntimeError("Voice lines need vgmstream to decode the game's sound banks, and it wasn't found. "
                           "Reinstall limbex, or set its path in Settings.")
    banks = sorted(str(p) for d in bank_dirs for p in Path(d).glob("*.bank"))
    sig = f"{'vgmstream' if deps.vgmstream() else 'fmod'}:{len(banks)}:{sum(os.path.getsize(b) for b in banks)}"
    f = Path(out_dir) / ".index" / "clips.json"
    if f.is_file():
        d = json.loads(f.read_text())
        if d.get("sig") == sig:
            return d["banks"]
    log(f"Listing voice clips in {len(banks)} sound banks...")
    if procs:
        with Pool(procs, initializer=worker_init) as p:
            res = list(p.imap_unordered(_list, banks, chunksize=8))
    else:
        res = [_list(b) for b in banks]
    bad = [(b, err) for b, _, err in res if err]
    for b, err in bad:
        log(f"Couldn't read {os.path.basename(b)}: {err}")
    idx = {b: names for b, names, _ in res}
    if not bad:  # an index with holes isn't cached: the next run retries
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"sig": sig, "banks": idx}))
    return idx


def _extract(job):
    """job = (bank, {clip name: output file}) -> number written."""
    bank, want = job
    n = 0
    if deps.vgmstream():
        for i, name in enumerate(list_bank(bank), 1):
            f = want.get(name)
            if f and not os.path.exists(f):
                decode(bank, i, f); n += 1
        return n
    from fmod_toolkit.fmod import subsound_to_wav
    s = _open(bank)
    if s is None:
        return 0
    for k in range(s.num_subsounds):
        sub = s.get_subsound(k)
        f = want.get(_name(sub))
        if f and not os.path.exists(f):
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "wb") as fh:
                fh.write(subsound_to_wav(sub))
            n += 1
    s.release()
    return n


def battle_jobs(idx, sinner, out):
    """Battle/lobby voice (voice/battle/<id>/) and skill sound effects (sfx/)."""
    ids = re.compile(rf"(?<!\d)(1{sinner.nn}\d\d|2{sinner.nn}\d\d)(?!\d)")
    name = re.compile(rf"(?i){sinner.alt}")
    jobs, used = [], set()
    for bank, names in sorted(idx.items()):
        want, sfx = {}, os.path.basename(bank).startswith("SFX")
        for c in names:
            m = ids.search(c)
            if not (m or name.search(c)):
                continue
            safe = re.sub(r"[^\w.\-]", "_", c)
            sub = "sfx" if sfx else f"voice/battle/{m[1] if m else 'other'}"
            f = os.path.join(out, sub, safe + ".wav")
            if f in used:  # same clip name in another bank: keep both
                f = f[:-4] + "_" + os.path.basename(bank).split(".")[0] + ".wav"
            used.add(f); want[c] = f
        if want:
            jobs.append((bank, want))
    return jobs


def story_effects(rows):
    """{(story, line id): clip id} from every Story/Effect/<story>.json in the cache. Main process only."""
    by_bundle = {}
    for b, pid, t, n, c in rows:
        if t == "TextAsset" and "/Story/Effect/" in c:
            by_bundle.setdefault(b, {})[pid] = os.path.basename(c)[:-5]
    out = {}
    for b, pids in by_bundle.items():
        for o in unity.load(b).objects:
            if o.path_id in pids:
                s = o.read().m_Script
                try:
                    data = json.loads(s if isinstance(s, str) else s.decode("utf-8-sig"))
                except ValueError:
                    continue
                for x in data.get("dataList", []):
                    v = x.get("voice")
                    if v and isinstance(x.get("id"), int) and re.fullmatch(r"\w+-\d+", v):
                        out[(pids[o.path_id], x["id"])] = v
    return out


def story_jobs(idx, effects, localize, sinner, out, lang="en"):
    """Her voiced story lines -> voice/story/<story>_<line>.wav + transcript.tsv (subtitle in `lang`)."""
    d = Path(localize) / lang / "StoryData"
    pre = lang.upper() + "_"
    lines = {}
    for f in d.glob(pre + "*.json") if d.is_dir() else []:
        try:
            data = json.loads(f.read_text(encoding="utf-8-sig"))
        except ValueError:
            continue
        for x in data.get("dataList", []):
            if x.get("model") == sinner.speaker and isinstance(x.get("id"), int):
                lines[(f.stem[len(pre):], x["id"])] = x.get("content", "")
    want = {v: k for k, v in effects.items() if k in lines}  # clip -> (story, line)
    where, rows = {}, []
    for bank, names in idx.items():
        for c in names:
            if c in want and c not in where:
                where[c] = bank
    per_bank = {}
    for c, bank in where.items():
        story, i = want[c]
        f = os.path.join(out, "voice", "story", f"{story}_{i:03d}.wav")
        per_bank.setdefault(bank, {})[c] = f
        rows.append((os.path.basename(f), story, i, c, lines[(story, i)]))
    if rows:
        os.makedirs(os.path.join(out, "voice", "story"), exist_ok=True)
        with open(os.path.join(out, "voice", "story", "transcript.tsv"), "w", encoding="utf-8") as t:
            t.write("file\tstory\tline\tclip\ttext\n")
            for r in sorted(rows, key=lambda r: (r[1], r[2])):
                t.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in r) + "\n")
    return list(per_bank.items()), len(lines), len(want) - len(where)


def run(jobs, procs):
    if not jobs:
        return 0
    with Pool(procs, initializer=worker_init) as p:
        return sum(p.map(_extract, jobs))
