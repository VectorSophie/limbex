"""Audio: the game's FMOD sound banks, one entity per logical bank (X.bank + its X.assets.bank), grouped by what the
name says it holds. Export decodes every clip to WAV through vgmstream, named by its clip name."""
import os
import re

from . import ContentGroup, Entity, Facet, Job
from .. import paths

KIND = "audio"
STATIC = ()
LOC_TABLES = ()
LINES = True  # its clips, playable, with subtitles (lines.list)
NAME = {"en": "Audio", "kr": "오디오", "jp": "オーディオ"}
FACETS = ("category", "event")
INSTALL = ("StreamingAssets/Assets/Sound/FMODBuilds/*",)  # the sound banks, listed directly
PREVIEWS = False  # no art or animation: the inspector shows what the bank is
CONTENTS = (("audio", {"en": "Audio (WAV)", "kr": "오디오 (WAV)", "jp": "オーディオ (WAV)"}, True),)
CATEGORIES = (("BGM", "BGM", "BGM", "BGM"), ("Voice", "Voice", "음성", "ボイス"), ("SFX", "SFX", "효과음", "効果音"),
              ("RPG", "RPG", "RPG", "RPG"), ("Story", "Story", "스토리", "ストーリー"), ("Event", "Event", "이벤트", "イベント"),
              ("Other", "Other", "기타", "その他"))


def category(name):
    for pre, c in (("BGM", "BGM"), ("Voice", "Voice"), ("SFX", "SFX"), ("RPG", "RPG"), ("RPC", "RPG")):
        if name.startswith(pre):
            return c
    if re.match(r"ES?\d", name):  # E302B, ES12...: event chapters
        return "Event"
    if re.match(r"S\d|\dD\d", name):  # S648A...: story chapters; 1D101A...: story voice lines
        return "Story"
    if "RPG" in name:  # CP10-RPG-A: Canto 10's RPG layer
        return "RPG"
    return "Other"


def entities(static, loc, cat=None):
    game = cat.meta("game") if cat is not None else None
    banks = {}
    for d in paths.bank_dirs(game) if game else []:
        for p in sorted(d.glob("*.bank")):
            banks.setdefault(p.name[:-len(".bank")].removesuffix(".assets"), []).append(str(p))
    order = [c[0] for c in CATEGORIES]
    return [Entity(KIND, n, {"en": n}, (order.index(category(n)), n), {"files": fs, "category": category(n),
                                                                        "bytes": sum(os.path.getsize(f) for f in fs)})
            for n, fs in banks.items()]


def facets(e):
    c = next(x for x in CATEGORIES if x[0] == e.data["category"])
    return [Facet("category", c[0], {"en": c[1], "kr": c[2], "jp": c[3]})]


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Audio")


def plan(db, e, options):
    fs = e.data["files"]
    return [Job(fs[0], fs[0], e.data["bytes"], "limbex.kinds.audio:export_bank",
                {"files": fs, "folder": f"{e.data['category']}/{e.key}", "out": None, "want": None})]


def export_bank(files, folder, out, want=None):
    """Worker: every clip of the bank -> out/folder/<clip name>.wav (vgmstream)."""
    from .. import deps, voice
    if want is not None and "audio" not in want:
        return {"files": [], "counts": {}}
    if not deps.vgmstream():
        raise RuntimeError("Decoding sound banks needs vgmstream, which wasn't found. Reinstall limbex.")
    done, seen = [], set()
    for f in files:
        for i, name in enumerate(voice.list_bank(f), 1):
            base = re.sub(r'[\\/:*?"<>|\s]+', "_", name or f"clip_{i}").strip("_") or f"clip_{i}"
            n, k = base, 2
            while n in seen:  # repeated clip names inside a bank
                n, k = f"{base}_{k}", k + 1
            seen.add(n)
            dst = os.path.join(out, folder, n + ".wav")
            voice.decode(f, i, dst)
            done.append({"path": dst, "bundle": f, "path_id": i, "role": "derived"})
    return {"files": done, "counts": {"audio": len(done)}}


def thumb_source(db, e, variant="ut1"):
    return None


def anim_source(db, e):
    return None
