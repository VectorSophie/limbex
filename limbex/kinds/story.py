"""Story art: one entity per folder of story CGs (Story/CG/<episode>) or standing sprites, and one Character per
standing art the story's model codes use (ScenarioModelCodeAddressable: code -> names, fileName). A standing model
(.psb) is a flat prefab of layer sprites (default body with its neutral face, face_<feeling> patches, a 'pivot' head
marker to skip), each with its own position and sort order: expressions assemble from those alone
(docs/surveys/0.5/npc-story-ui.md)."""
import os
import re

from . import ContentGroup, Entity, Facet, Job
from .. import unity

KIND = "story"
STATIC = ()
LOC_TABLES = ()
NAME = {"en": "Story", "kr": "스토리", "jp": "ストーリー"}
FACETS = ("type", "episode")
CONTENTS = (("images", {"en": "Images", "kr": "이미지", "jp": "画像"}, True),
            ("spine", {"en": "Spine", "kr": "스파인", "jp": "Spine"}, True))
TYPES = {"Character": ("character", {"en": "Characters", "kr": "캐릭터", "jp": "キャラクター"}),
         "Spine": ("spine", {"en": "Story Spine", "kr": "스토리 스파인", "jp": "ストーリーSpine"}),
         "CG": ("cg", {"en": "CG", "kr": "CG", "jp": "CG"}), "StandingModel": ("standing", {"en": "Standing", "kr": "스탠딩", "jp": "立ち絵"}),
         "StandingSprite": ("standing", {"en": "Standing", "kr": "스탠딩", "jp": "立ち絵"})}
WHERE = re.compile(r"/Story/(CG|StandingModel|StandingSprite)/([^/]+)/")


def _model_codes(cat):
    """[code entries] from ScenarioModelCodeAddressable (a static-data TextAsset): name, kr/jp/en names and nicknames,
    fileName, presentation fields."""
    import json
    r = next(iter(cat.select(type="TextAsset", name_glob="ScenarioModelCodeAddressable")), None) if cat is not None else None
    if r is None:
        return []
    o = next((o for o in unity.load(r[0]).objects if o.path_id == r[1]), None)
    s = o.read().m_Script if o is not None else ""
    try:
        return json.loads(s if isinstance(s, str) else s.decode("utf-8-sig")).get("assetData") or []
    except ValueError:
        return []


def _characters(cat):
    """One Character per standing art: the codes using it, names from the first named code."""
    arts = {}
    for r in cat.select(type="GameObject", container_glob="*/Story/StandingModel/*"):
        if r[4].endswith(".psb") and r[3] == os.path.basename(r[4])[:-4]:
            arts.setdefault(r[3], ("model", r[4]))
    for r in cat.select(type="Sprite", container_glob="*/Story/StandingSprite/*"):
        arts.setdefault(r[3], ("sprite", r[4]))
    by_art = {}
    for c in _model_codes(cat):
        if c.get("fileName") in arts:
            by_art.setdefault(c["fileName"], []).append(c)
    out = []
    for art, codes in by_art.items():
        first = next((c for c in codes if c.get("enname")), codes[0])
        names = {}
        for lang, n, nick in (("en", "enname", "enNickName"), ("kr", "krname", "nickName"), ("jp", "jpname", "jpNickName")):
            if first.get(n):
                names[lang] = first[n] + (f" · {first[nick]}" if first.get(nick) else "")
        kind, container = arts[art]
        out.append(Entity(KIND, f"character/{art}", names or {"en": art.replace("_", " ")}, (False, -1, names.get("en", art)),  # like the folders' keys, first
                          {"type": "character", "folder": art, "episode": None, "art": kind, "container": container,
                           "codes": [c["name"] for c in codes]}))
    return out


def entities(static, loc, cat=None):
    groups = {}
    for r in (cat.select(type="Sprite", container_glob="*/Story/*") if cat is not None else []):
        m = WHERE.search(r[4])
        if m:
            t = TYPES[m[1]][0]
            g = groups.setdefault(f"{t}/{m[2]}", {"type": t, "folder": m[2], "n": 0, "prefixes": []})
            g["n"] += 1
            if r[4][:m.end(2)] + "/" not in g["prefixes"]:  # standing art: the same folder under StandingModel and StandingSprite
                g["prefixes"].append(r[4][:m.end(2)] + "/")
    out = []
    for k, g in groups.items():
        ep = re.match(r"(?i)ep(\d+)", g["folder"])
        name = g["folder"].removesuffix(".psb").replace("_", " ")
        out.append(Entity(KIND, k, {"en": ("CG " if g["type"] == "cg" else "") + name},
                          (g["type"] != "cg", int(ep[1]) if ep else 99, g["folder"]), dict(g, episode=int(ep[1]) if ep else None)))
    return out + (_characters(cat) + _spines(cat) if cat is not None else [])


def _reaches_atlas(bundle, path_id):
    from .. import identities
    try:
        root = next((o for o in unity.load(bundle).objects if o.path_id == path_id), None)
        return root is not None and any(o.type.name == "TextAsset" and (o.peek_name() or "").endswith(".atlas")
                                        for o in identities._reachable(root).values())
    except Exception:
        return False


def _spines(cat):
    """Story Spine scenes: prefabs under Story/ whose name says Spine (Cp5_StorySpine, Story_7_2 under Story/Spine)."""
    out, seen = [], set()
    for r in cat.select(type="GameObject", container_glob="*/Story/*"):
        if r[4].endswith(".prefab") and ("Spine" in r[3] or "/Story/Spine/" in r[4]) and r[3] == os.path.basename(r[4])[:-7] \
                and r[3] not in seen:
            seen.add(r[3])
            if not _reaches_atlas(r[0], r[1]):  # most "StorySpine" prefabs are effect objects without a skeleton
                continue
            out.append(Entity(KIND, f"spine/{r[3]}", {"en": r[3].replace("_", " ")}, (True, 200, r[3]),
                              {"type": "spine", "folder": r[3], "episode": None, "container": r[4]}))
    return out


def facets(e):
    lab = next(l for t, l in TYPES.values() if t == e.data["type"])
    ep = e.data["episode"]
    return [Facet("type", e.data["type"], lab),
            Facet("episode", str(ep) if ep else "other", {"en": f"Chapter {ep}", "kr": f"{ep}장", "jp": f"{ep}章"} if ep else
                  {"en": "Characters", "kr": "캐릭터", "jp": "キャラクター"})]


def _layers(root):
    """[(sort order, name, local position, sprite)] of a standing model's layer renderers."""
    out = []
    go = root.read()
    tr = go.m_Transform.read()
    for ch in tr.m_Children:
        g = ch.read().m_GameObject.read()
        for cp in g.m_Component:
            x = cp.component.read() if hasattr(cp, "component") else cp.read()
            if type(x).__name__ == "SpriteRenderer" and x.m_Sprite.m_PathID:
                out.append((x.m_SortingOrder, g.m_Name, ch.read().m_LocalPosition, x.m_Sprite.read()))
    return sorted(out, key=lambda q: q[0])


def expressions(layers):
    """'default' (the body with its neutral face) and every face_<feeling> layer."""
    return ["default"] + [n[5:] for _, n, _, _ in layers if n.startswith("face_")]


def compose(layers, expression):
    """-> (PIL image, pivot x, pivot y): the body plus the face patch, placed by the layers' own positions (pivot =
    the body's position, so poses line up across expressions). The 'pivot' head marker is never drawn."""
    from PIL import Image
    want = {"default"} | ({f"face_{expression}"} if expression != "default" else set())
    ims = []
    for _, n, p, sp in layers:
        if n in want:
            im, ppu = sp.image, sp.m_PixelsToUnits or 100
            ims.append((im, p.x * ppu - sp.m_Pivot.x * im.width, p.y * ppu + (1 - sp.m_Pivot.y) * im.height))
    if not ims:
        return None, 0, 0
    minx, maxy = min(a[1] for a in ims), max(a[2] for a in ims)
    w = int(max(a[1] + a[0].width for a in ims) - minx) + 1
    h = int(maxy - min(a[2] - a[0].height for a in ims)) + 1
    canvas = Image.new("RGBA", (w, h))
    for im, cx, cy in ims:
        canvas.alpha_composite(im.convert("RGBA"), (round(cx - minx), round(maxy - cy)))
    return canvas, -minx, maxy


def _art_root(db, e):
    r = next((r for r in db.select(type="GameObject", name_glob=e.data["folder"]) if r[4] == e.data["container"]), None)
    return (r[0], r[1]) if r else None


def pose_clips(db, e, d):
    """Preview clips for a Character: one still per expression, an 'expression' parameter choosing among them."""
    if e.data.get("type") != "character":
        return None
    os.makedirs(d, exist_ok=True)
    if e.data["art"] == "sprite":
        r = next((r for r in db.select(type="Sprite", name_glob=e.data["folder"]) if r[4] == e.data["container"]), None)
        if not r:
            return []
        from ..preview import _obj
        im = _obj(r[0], r[1]).read().image  # decoded once
        f = os.path.join(d, "default.png"); im.save(f)
        return [{"name": "default", "action": "Pose", "group": "idle/move", "ppu": 100,
                 "frames": [{"file": f, "px": im.width / 2, "py": im.height / 2, "w": im.width, "h": im.height, "t": 0.0}]}]
    b, pid = _art_root(db, e) or (None, None)
    if b is None:
        return []
    from ..preview import _obj
    layers = _layers(_obj(b, pid))
    exprs = expressions(layers)
    out = []
    for x in exprs:
        im, px, py = compose(layers, x)
        if im is None:
            continue
        f = os.path.join(d, f"{x}.png"); im.save(f)
        out.append({"name": x, "action": "Pose", "group": "idle/move", "ppu": 100, "choice": [x],
                    "params": [{"name": "expression", "values": exprs}],
                    "frames": [{"file": f, "px": round(px, 1), "py": round(py, 1), "w": im.width, "h": im.height, "t": 0.0}]})
    return out


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Story")


def _rows(db, e):
    if e.data["type"] == "character":
        return [r for r in db.select(type="Sprite", container_glob=f"{e.data['container']}*")]
    if e.data.get("prefixes"):  # literal folder prefixes: index ranges (a leading * scanned every asset row)
        return [r for p in e.data["prefixes"] for r in db.select(type="Sprite", container_glob=p.replace("[", "[[]") + "*")]
    sub = {"cg": ("CG",), "standing": ("StandingModel", "StandingSprite")}[e.data["type"]]
    return [r for s in sub for r in db.select(type="Sprite", container_glob=f"*/Story/{s}/{e.data['folder']}/*")]


def plan(db, e, options):
    if e.data["type"] == "spine":  # the Spine pipeline shared with enemies and identities (_unit.export_spine)
        r = next((r for r in db.select(type="GameObject", name_glob=e.data["folder"]) if r[4] == e.data["container"]), None)
        return [Job(r[0], r[0], os.path.getsize(r[0]) if os.path.exists(r[0]) else 0, "limbex.kinds._unit:export_spine",
                    {"bundle": r[0], "path_id": r[1], "folder": f"Spine/{e.data['folder']}", "out": None, "want": None, "png": "fast"},
                    db.dep_bytes(r[0]))] if r else []
    if e.data["type"] == "character" and e.data["art"] == "model":
        b, pid = _art_root(db, e) or (None, None)
        return [Job(b, b, os.path.getsize(b) if os.path.exists(b) else 0, "limbex.kinds.story:export_character",
                    {"bundle": b, "path_id": pid, "folder": f"Characters/{e.data['folder']}", "out": None, "want": None, "png": "fast"},
                    db.dep_bytes(b))] if b else []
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


def export_character(bundle, path_id, folder, out, want=None, png="fast"):
    """Worker: poses/<expression>.png (assembled) and parts/<layer>.png for one standing model."""
    if want is not None and "images" not in want:
        return {"files": [], "counts": {}}
    unity.PNG_LEVEL = unity.PNG_LEVELS[png]
    root = next(o for o in unity.load(bundle).objects if o.path_id == path_id)
    layers, files = _layers(root), []
    for x in expressions(layers):
        im, _, _ = compose(layers, x)
        if im is not None:
            f = os.path.join(out, folder, "poses", f"{x}.png")
            os.makedirs(os.path.dirname(f), exist_ok=True); im.save(f)
            files.append({"path": f, "bundle": bundle, "path_id": path_id, "role": "derived"})
    for _, n, _, sp in layers:
        if n != "pivot":
            f = os.path.join(out, folder, "parts", f"{n}.png")
            os.makedirs(os.path.dirname(f), exist_ok=True); sp.image.save(f)
            files.append({"path": f, "bundle": unity.CAB_MAP.get(sp.object_reader.assets_file.name.lower(), bundle),
                          "path_id": sp.object_reader.path_id, "role": "owns"})
    return {"files": files, "counts": {"images": len(files)}}


def finish(db, e, base, options, converter, records=None):
    """Story Spine: the identity post-pass (pages from other bundles, rigs, .skel conversion, spine.check)."""
    if e.data.get("type") != "spine" or not records:
        return []
    from . import identity
    return identity.finish(db, e, base, options, converter, records=records)


def thumb_source(db, e, variant="ut1"):
    if e.data["type"] == "spine":
        return None
    if e.data["type"] == "character":
        rows = [r for r in _rows(db, e) if r[3] == "default"] or _rows(db, e)
        return (rows[0][0], rows[0][1]) if rows else None
    rows = sorted(_rows(db, e), key=lambda r: r[3])
    return (rows[0][0], rows[0][1]) if rows else None


def anim_source(db, e):
    return None

