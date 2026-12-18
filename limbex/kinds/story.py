"""Story art: one entity per folder of story CGs (Story/CG/<episode>) or standing models / sprites
(Story/StandingModel|StandingSprite/<episode or character>). Standing models are layered part sprites (.psb): they
export as their parts. shortcut: no assembled standing poses yet (needs the PSB rig), add with the story viewer."""
import os
import re

from . import ContentGroup, Entity, Facet, Job
from .. import unity

KIND = "story"
STATIC = ()
LOC_TABLES = ()
NAME = {"en": "Story", "kr": "스토리", "jp": "ストーリー"}
FACETS = ("type", "episode")
CONTENTS = (("images", {"en": "Images", "kr": "이미지", "jp": "画像"}, True),)
TYPES = {"CG": ("cg", {"en": "CG", "kr": "CG", "jp": "CG"}), "StandingModel": ("standing", {"en": "Standing", "kr": "스탠딩", "jp": "立ち絵"}),
         "StandingSprite": ("standing", {"en": "Standing", "kr": "스탠딩", "jp": "立ち絵"})}
WHERE = re.compile(r"/Story/(CG|StandingModel|StandingSprite)/([^/]+)/")


def entities(static, loc, cat=None):
    groups = {}
    for r in (cat.select(type="Sprite", container_glob="*/Story/*") if cat is not None else []):
        m = WHERE.search(r[4])
        if m:
            t = TYPES[m[1]][0]
            g = groups.setdefault(f"{t}/{m[2]}", {"type": t, "folder": m[2], "n": 0})
            g["n"] += 1
    out = []
    for k, g in groups.items():
        ep = re.match(r"(?i)ep(\d+)", g["folder"])
        name = g["folder"].removesuffix(".psb").replace("_", " ")
        out.append(Entity(KIND, k, {"en": ("CG " if g["type"] == "cg" else "") + name},
                          (g["type"] != "cg", int(ep[1]) if ep else 99, g["folder"]), dict(g, episode=int(ep[1]) if ep else None)))
    return out


def facets(e):
    lab = next(l for t, l in TYPES.values() if t == e.data["type"])
    ep = e.data["episode"]
    return [Facet("type", e.data["type"], lab),
            Facet("episode", str(ep) if ep else "other", {"en": f"Chapter {ep}", "kr": f"{ep}장", "jp": f"{ep}章"} if ep else
                  {"en": "Characters", "kr": "캐릭터", "jp": "キャラクター"})]


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Story")


def _rows(db, e):
    sub = {"cg": ("CG",), "standing": ("StandingModel", "StandingSprite")}[e.data["type"]]
    return [r for s in sub for r in db.select(type="Sprite", container_glob=f"*/Story/{s}/{e.data['folder']}/*")]


def plan(db, e, options):
    items = {}
    for b, pid, *_ in _rows(db, e):
        items.setdefault(b, []).append(pid)
    sub = f"{'CG' if e.data['type'] == 'cg' else 'Standing'}/{e.data['folder']}"
    return [Job(b, b, os.path.getsize(b) if os.path.exists(b) else 0, "limbex.kinds.story:export_items",
                {"bundle": b, "pids": pids, "folder": sub, "out": None, "want": None, "png": "fast"}, db.dep_bytes(b))
            for b, pids in items.items()]


def export_items(bundle, pids, folder, out, want=None, png="fast"):
    if want is not None and "images" not in want:
        return {"files": [], "counts": {}}
    unity.PNG_LEVEL = unity.PNG_LEVELS[png]
    keep, files = set(pids), []
    for o in unity.load(bundle).objects:
        if o.path_id in keep:
            f = unity.save(o, os.path.join(out, folder, unity.safe_name(o)))
            files.append({"path": f, "bundle": unity.CAB_MAP.get(o.assets_file.name.lower(), bundle), "path_id": o.path_id, "role": "owns"})
    return {"files": files, "counts": {"images": len(files)}}


def thumb_source(db, e, variant="ut1"):
    rows = sorted(_rows(db, e), key=lambda r: r[3])
    return (rows[0][0], rows[0][1]) if rows else None


def anim_source(db, e):
    return None

