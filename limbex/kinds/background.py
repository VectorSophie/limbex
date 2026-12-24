"""Backgrounds: battle maps and story backgrounds (docs/game-data-notes.md#encounters-and-stages).

A battle map is a BattleMapPreset_<map> prefab: a layered scene (sprites or textured quads at depth, particles,
animators) the stages name by battleMapInfo.mapName. limbex doesn't render scenes; nearly every preset points to the
game's own flattened composite (_defaultMapSprite, 2000x1200), which is the preview and the main export, with the
map's layer sprites beside it. Story backgrounds are flat sprites under Story/Backgrounds/<episode>/."""
import os
import re

from . import ContentGroup, Entity, Facet, Job
from .. import identities, unity

KIND = "background"
STATIC = ("battle-story", "battle-ab", "battle-dungeon", "battle-mirrordungeon", "battle-railway-dungeon", "battle-bossraid",
          "battle-exp-dungeon", "battle-thread-dungeon")
LOC_TABLES = ()
NAME = {"en": "Backgrounds", "kr": "배경", "jp": "背景"}
FACETS = ("type", "mode", "episode", "event")
CONTENTS = (("images", {"en": "Images", "kr": "이미지", "jp": "画像"}, True),
            ("layers", {"en": "Map layers", "kr": "맵 레이어", "jp": "マップレイヤー"}, True))
TYPES = {"battle": {"en": "Battle maps", "kr": "전투 맵", "jp": "戦闘マップ"}, "story": {"en": "Story backgrounds", "kr": "스토리 배경", "jp": "ストーリー背景"}}
MODES = {"battle-story": "story", "battle-ab": "story", "battle-dungeon": "story", "battle-mirrordungeon": "mirror_dungeon",
         "battle-railway-dungeon": "railway", "battle-bossraid": "reflectrial", "battle-exp-dungeon": "luxcavation",
         "battle-thread-dungeon": "luxcavation"}
PRESET = "BattleMapPreset_"


def _usage(static):
    """{map name: (stage count, {modes})}: every wave's map, a wave without one keeping the previous wave's."""
    out = {}
    for table, mode in MODES.items():
        for st in static.get(table, []):
            cur, seen = None, set()
            for w in st.get("waveList") or []:
                cur = ((w.get("battleMapInfo") or {}).get("mapName")) or cur
                if cur and cur not in seen:
                    seen.add(cur)
                    n, modes = out.get(cur, (0, set()))
                    out[cur] = (n + 1, modes | {mode})
    return out


def entities(static, loc, cat=None):
    if cat is None:
        return []
    use, out, seen = _usage(static), [], set()
    for r in cat.select(type="GameObject", name_glob=f"{PRESET}*"):
        if not r[4].endswith(".prefab") or r[3] in seen:
            continue
        seen.add(r[3])
        name = r[3][len(PRESET):]
        n, modes = use.get(name, (0, set()))
        out.append(Entity(KIND, f"battle/{name}", {"en": name.replace("_", " ")}, (0, name),
                          {"type": "battle", "container": r[4], "map": name, "stages": n, "modes": sorted(modes) or ["unused"]}))
    for r in cat.select(type="Sprite", container_glob="*/Story/Backgrounds/*"):
        m = re.search(r"/Story/Backgrounds/(?:([^/]+)/)?[^/]+$", r[4])
        if not m or f"story/{r[3]}" in seen:
            continue
        seen.add(f"story/{r[3]}")
        out.append(Entity(KIND, f"story/{r[3]}", {"en": r[3].replace("_", " ")}, (1, m[1] or "", r[3]),
                          {"type": "story", "container": r[4], "episode": m[1] or "other"}))
    return out


def facets(e):
    d = e.data
    fs = [Facet("type", d["type"], TYPES[d["type"]])]
    from .enemy import MODES as LABELS
    fs += [Facet("mode", m, dict(zip(("en", "kr", "jp"), LABELS[m]))) for m in d.get("modes", []) if m in LABELS]
    if d.get("episode"):
        fs.append(Facet("episode", d["episode"], {"en": d["episode"]}))
    return fs


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Backgrounds")


def _root(db, e):
    return next(((r[0], r[1]) for r in db.select(type="GameObject", name_glob=PRESET + e.data["map"]) if r[4] == e.data["container"]), None)


def composite(root):
    """The preset's flattened background sprite (_defaultMapSprite), or None."""
    for cp in root.read().m_Component:
        o = cp.component
        t = identities._target(root, o.m_FileID, o.m_PathID)
        if t is None or t.type.name != "MonoBehaviour":
            continue
        try:
            tt = t.read_typetree()
        except Exception:
            continue
        p = tt.get("_defaultMapSprite")
        if p and p.get("m_PathID"):
            return identities._target(t, p["m_FileID"], p["m_PathID"])
    return None


def thumb_source(db, e, variant="ut1"):
    if e.data["type"] == "story":
        r = next((r for r in db.select(type="Sprite", name_glob=e.key[6:]) if r[4] == e.data["container"]), None)
        return (r[0], r[1]) if r else None
    b = _root(db, e)
    if not b:
        return None
    from ..preview import _obj  # the preview worker's open bundle: the thumbnail renders from the same one
    s = composite(_obj(b[0], b[1]))
    return (unity.CAB_MAP.get(s.assets_file.name.lower(), b[0]), s.path_id) if s is not None else None


def anim_source(db, e):
    return None


def plan(db, e, options):
    if e.data["type"] == "story":
        r = next((r for r in db.select(type="Sprite", name_glob=e.key[6:]) if r[4] == e.data["container"]), None)
        roots = [(r[0], r[1])] if r else []
        sub = f"Story/{e.data['episode']}"
    else:
        r = _root(db, e)
        roots, sub = ([r] if r else []), f"Battle/{e.data['map']}"
    return [Job(b, b, os.path.getsize(b) if os.path.exists(b) else 0, "limbex.kinds.background:export_background",
                {"bundle": b, "path_id": pid, "kind": e.data["type"], "folder": sub, "out": None, "want": None, "png": "fast"},
                db.dep_bytes(b)) for b, pid in roots]


def export_background(bundle, path_id, kind, folder, out, want=None, png="fast"):
    """Worker: a story background's sprite; a battle map's composite, and its layer sprites under layers/."""
    unity.PNG_LEVEL = unity.PNG_LEVELS[png]
    root = next((o for o in unity.load(bundle).objects if o.path_id == path_id), None)
    files = []

    def save(o, sub):
        f = unity.save(o, os.path.join(out, folder, sub, unity.safe_name(o)))
        files.append({"path": f, "bundle": unity.CAB_MAP.get(o.assets_file.name.lower(), bundle), "path_id": o.path_id, "role": "owns"})
    if root is None:
        return {"files": [], "counts": {}}
    if kind == "story":
        if want is None or "images" in want:
            save(root, "")
        return {"files": files, "counts": {"images": len(files)}}
    comp = composite(root)
    if comp is not None and (want is None or "images" in want):
        save(comp, "")
    if want is None or "layers" in want:
        for o in identities._reachable(root).values():
            if o.type.name == "Sprite" and (comp is None or o.path_id != comp.path_id):
                try:
                    save(o, "layers")
                except Exception:
                    continue
    return {"files": files, "counts": {"images": len(files)}}
