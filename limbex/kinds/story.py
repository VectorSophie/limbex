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
STATIC = ("storytheater-main", "storytheater-other", "storytheater-personality", "part", "enemy", "abnormality-unit")  # dialogue placement (+ stage refs below)
DIALOGUE_STAGES = ("battle-story", "battle-ab", "battle-dungeon")
INSTALL = ("Assets/Resources_moved/Localize/*/StoryData/*", "Assets/Resources_moved/Localize/*/*_ScenarioModelCodes*")  # read directly
LOC_TABLES = ("StageChapterText", "UnlockCode", "StageNode")
NAME = {"en": "Story", "kr": "스토리", "jp": "ストーリー"}
FACETS = ("type", "episode", "event")
LINES = True
AFTER = ("identity",)  # identity stories are named after their identity  # dialogue: every line, with its voice where one survives
CONTENTS = (("dialogue", {"en": "Dialogue (text, JSON, subtitles)", "kr": "대사 (텍스트, JSON, 자막)", "jp": "セリフ (テキスト, JSON, 字幕)"}, True),
            ("images", {"en": "Images", "kr": "이미지", "jp": "画像"}, True),
            ("spine", {"en": "Spine", "kr": "스파인", "jp": "Spine"}, True))
TYPES = {"Dialogue": ("dialogue", {"en": "Dialogue", "kr": "대사", "jp": "セリフ"}),
         "Character": ("character", {"en": "Characters", "kr": "캐릭터", "jp": "キャラクター"}),
         "Cutscene": ("cutscene", {"en": "Cutscenes", "kr": "연출", "jp": "演出"}),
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
    chars = _characters(cat) if cat is not None else []
    return out + chars + (_spines(cat) if cat is not None else []) + _cutscenes(static, cat) + _dialogues(static, loc, cat, chars)


_CUT = {}


def cutscene_appearances(static, cat):
    """Units whose battle prefab is gone but whose appearance survives inside an in-battle cutscene prefab
    (ProduceObject_*): {object name: {object, expected, units, match, cutscene}}. match "name": an object of exactly
    the unit's appearance name; "id": the only appearance object of the same numeric id (1297_DistortedMeyersAppearance
    for the units' 1297_DistortedMayorsAppearance). Only objects without an addressable key count: they are what
    survives as a dependency. Cached per rebuild (the unit tables are shared)."""
    units = [u for t in ("enemy", "abnormality-unit") for u in static.get(t, [])]
    k = (id(static.get("enemy")), id(static.get("abnormality-unit")))
    if k in _CUT or cat is None:
        return _CUT.get(k, {})
    by_app = {}
    for u in units:
        if u.get("appearance"):
            by_app.setdefault(u["appearance"], []).append(u["id"])
    found = {}
    for app, ids in by_app.items():
        rows = cat.select(type="GameObject", name_glob=app.replace("[", "[[]"))
        if any(r[4] and r[3] == app for r in rows):
            continue  # it has its own prefab
        hit = next((r for r in rows if not r[4] and r[3] == app), None)
        match = "name"
        if hit is None and re.match(r"^\d+_", app):
            pre = app.split("_", 1)[0] + "_"
            cands = {r[3]: r for r in cat.select(type="GameObject", name_glob=pre + "*Appearance*") if not r[4]}
            if len(cands) == 1:
                hit, match = next(iter(cands.values())), "id"
        if hit is None:
            continue
        cuts = [r for r in cat.select(bundle=hit[0]) if r[2] == "GameObject" and r[3].startswith("ProduceObject_") and r[4]]
        if len(cuts) > 1:  # several cutscenes in that bundle: the one that reaches the object
            from .. import identities
            from ..preview import _obj
            cuts = [r for r in cuts if any(o.path_id == hit[1] for o in identities._reachable(_obj(r[0], r[1])).values())] or cuts
        if cuts:
            e = found.setdefault(hit[3], {"object": hit[3], "expected": app, "units": [], "match": match, "cutscene": cuts[0][3]})
            e["units"] += [i for i in ids if i not in e["units"]]
    _CUT.clear(); _CUT[k] = found
    return found


def _cutscenes(static, cat):
    """In-battle cutscene prefabs (ProduceObject_*): their sprites and animations through the prefab pipeline, and the
    units whose appearance survives only inside them (cutscene art, not a battle rig)."""
    if cat is None:
        return []
    inside = {}
    for a in cutscene_appearances(static, cat).values():
        inside.setdefault(a["cutscene"], []).append(a)
    out, seen = [], set()
    for r in cat.select(type="GameObject", name_glob="ProduceObject_*"):
        if r[4].endswith(".prefab") and r[3] not in seen and r[3] == os.path.basename(r[4])[:-7]:
            seen.add(r[3])
            out.append(Entity(KIND, f"cutscene/{r[3]}", {"en": r[3].removeprefix("ProduceObject_").replace("_", " ")}, (True, 250, r[3]),
                              {"type": "cutscene", "folder": r[3], "episode": None, "container": r[4], "appearances": inside.get(r[3], [])}))
    return out


def _dialogues(static, loc, cat, chars):
    """One Dialogue entry per story whose text survives (limbex/dialogue.py places it), with what else survives said
    separately: voiced (a Story/Effect script names its clips) and speakers whose standing art is missing."""
    from .. import dialogue, encounters, lines, paths
    game = cat.meta("game") if cat is not None else None
    if not game:
        return []
    locdir = paths.localize_dir(game)
    ids = sorted({re.sub(r"^[A-Z]{2}_|\.json$", "", os.path.basename(f)) for lang in ("en", "kr", "jp")
                  for f in (locdir / lang / "StoryData").glob(f"{lang.upper()}_*.json")})
    stage_sub = {n.get("stageId"): sc["id"] for p in static.get("part", []) for sc in p.get("subchapterList") or []
                 for n in sc.get("stageNodeList") or []}
    if cat is not None:
        from ..catalog import load_static
        static = dict(static, **load_static(cat, DIALOGUE_STAGES))
    idn = {int(e["key"]): e["names"] for e in (cat.query("identity", {}) if cat is not None else []) if e["key"].isdigit()}
    placed = dialogue.place(ids, static, encounters.chapters(static, loc), stage_sub, idn)
    voiced = {os.path.basename(r[4])[:-5] for r in (cat.select(type="TextAsset", container_glob="*/Story/Effect/*") if cat is not None else [])}
    with_art = {code for c in chars for code in c.data.get("codes") or []}
    who = lines.speakers(locdir)
    out = []
    for d in placed:
        text = lines.story_text(locdir, d["story"])
        if not text:
            continue
        models = sorted({t["model"] for t in text.values() if t.get("model")})
        missing = [(who.get(m) or {}).get("en") or m for m in models if m not in with_art]
        title = {}
        for lang in ("en", "kr", "jp"):
            t = (loc.get(lang, {}).get("StageNode", {}).get(d["node"]) or {}).get("title") if d["node"] else None
            if t:
                title[lang] = " ".join(t.split()) + (f" ({d['detail']})" if d.get("detail") else "")
        names = title or {"en": d["story"]}
        out.append(Entity(KIND, f"dialogue/{d['story']}", names, (True, 300, d["order"]),
                          dict(d, type="dialogue", folder=d["story"], episode_name=d["episode"], episode=None,
                               lines=len(text), langs=sorted({l for t in text.values() for l in t["text"]}),
                               voiced=d["story"] in voiced, speakers=len(models), missing_art=missing)))
    return out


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
            if not cat.memo(f"story.atlas:{r[0]}:{r[1]}", [r[0]], lambda: _reaches_atlas(r[0], r[1])):  # most "StorySpine" prefabs are effects
                continue
            out.append(Entity(KIND, f"spine/{r[3]}", {"en": r[3].replace("_", " ")}, (True, 200, r[3]),
                              {"type": "spine", "folder": r[3], "episode": None, "container": r[4]}))
    return out


def facets(e):
    lab = next(l for t, l in TYPES.values() if t == e.data["type"])
    if e.data["type"] == "dialogue":
        n = e.data.get("episode_name")
        return [Facet("type", "dialogue", lab), Facet("episode", f"d:{n}" if n else "d:unplaced",
                                                    {"en": n} if n else {"en": "Unplaced", "kr": "미분류", "jp": "未分類"})]
    ep = e.data["episode"]
    return [Facet("type", e.data["type"], lab),  # no episode (characters, cutscenes, Spine scenes): grouped by their type
            Facet("episode", str(ep) if ep else f"t:{e.data['type']}", {"en": f"Chapter {ep}", "kr": f"{ep}장", "jp": f"{ep}章"} if ep else lab)]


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


class _Prefab:  # what the shared prefab pipeline (_unit) expects: the prefab's name as the key
    def __init__(self, e):
        self.key, self.data = e.data["folder"], e.data


def want_for(e, want):
    """A cutscene's images are its prefab's sprites and animations (the _unit pipeline's names)."""
    if e.data.get("type") == "cutscene" and "images" in want:
        return [*want, "sprites", "animations"]
    return want


def plan(db, e, options):
    if e.data["type"] == "cutscene":
        from . import _unit
        return _unit.plan(db, _Prefab(e), f"Cutscenes/{e.data['folder']}", KIND)
    if e.data["type"] == "dialogue":
        from ..export import ascii_name
        from .. import paths, voice
        rows = db.select(type="TextAsset", container_glob=f"*/Story/Effect/{e.data['story']}.json") if e.data.get("voiced") else []
        clips = None
        if rows:
            try:  # clip -> bank for the subtitles' timing; the app folder's index (built once, cached)
                voice.clip_index(paths.bank_dirs(db.meta("game")), os.path.dirname(db.path), 0, log=lambda m: None)
                clips = os.path.join(os.path.dirname(db.path), ".index", "clips.json")
            except RuntimeError:  # no decoder: text and JSON still export, subtitles need the clips' lengths
                clips = None
        ep = ascii_name(e.data.get("episode_name") or "Unplaced")
        return [Job(f"{e.key}#dialogue", rows[0][0] if rows else "", 0, "limbex.kinds.story:export_dialogue",
                    {"story": e.data["story"], "info": {k: e.data.get(k) for k in ("episode_name", "group", "basis", "node", "detail", "voiced", "missing_art")},
                     "localize": str(paths.localize_dir(db.meta("game"))), "effect": list(rows[0]) if rows else None, "clips": clips,
                     "folder": f"Dialogue/{ep}", "out": None, "want": None})]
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
    if e.data["type"] in ("spine", "dialogue"):  # dialogue has no art of its own
        return None
    if e.data["type"] == "cutscene":
        return anim_source(db, e)  # the prefab's largest sprite
    if e.data["type"] == "character":
        rows = [r for r in _rows(db, e) if r[3] == "default"] or _rows(db, e)
        return (rows[0][0], rows[0][1]) if rows else None
    rows = sorted(_rows(db, e), key=lambda r: r[3])
    return (rows[0][0], rows[0][1]) if rows else None


def anim_source(db, e):
    if e.data.get("type") == "cutscene":
        from . import _unit
        return _unit.anim_source(db, _Prefab(e))
    return None



def _srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def export_dialogue(story, info, localize, effect, clips, folder, out, want=None):
    """Worker: <story>.txt / .json, and <story>.srt when voiced, per language (English unsuffixed, then .kr / .jp).
    The subtitles cover the voiced lines only, timed back to back over their clips (what a player of the clips in
    order hears): the game times a scene by its script, not by a track."""
    import json as _json
    from .. import lines, voice
    if want is not None and "dialogue" not in want:
        return {"files": [], "counts": {}}
    text, who = lines.story_text(localize, story), lines.speakers(localize)
    places = {}
    for lang in ("en", "kr", "jp"):
        for r in lines._rows(os.path.join(localize, lang, "StoryData", f"{lang.upper()}_{story}.json")):
            if isinstance(r, dict) and isinstance(r.get("id"), int) and r.get("place"):
                places.setdefault(r["id"], {})[lang] = r["place"]
    clip_of, where = {}, {}
    if effect:
        rows = [tuple(effect)]  # the catalog row: story_effects reads the story id from its container path
        clip_of = {line: c for (_, line), c in voice.story_effects(rows).items()}
        if clips and os.path.exists(clips):
            idx = _json.loads(open(clips, encoding="utf-8").read())["banks"]
            where = {c: (b, i) for b, names in idx.items() for i, c in enumerate(names, 1)}
    d = os.path.join(out, folder); os.makedirs(d, exist_ok=True)
    files = []
    rows = [{"id": i, "place": places.get(i), "speaker": who.get(t.get("model")) or ({"en": t["model"]} if t.get("model") else None),
             "text": t["text"], **({"clip": clip_of[i]} if i in clip_of else {})} for i, t in sorted(text.items())]
    f = os.path.join(d, f"{story}.json")
    with open(f, "w", encoding="utf-8") as fh:
        _json.dump({"story": story, **info, "lines": rows}, fh, ensure_ascii=False, indent=1)
    files.append(f)
    langs = [l for l in ("en", "kr", "jp") if any(l in r["text"] for r in rows)]
    lengths = {}
    if clip_of and where:
        for b in sorted({where[c][0] for c in clip_of.values() if c in where}):
            for c in lines.bank_listing(b):
                lengths[(b, c["index"])] = c.get("duration") or 0
    for lang in langs:
        suf = "" if lang == "en" else f".{lang}"
        f = os.path.join(d, f"{story}{suf}.txt")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(f"# {story}" + (f" - {info.get('episode_name')}" if info.get("episode_name") else "") + "\n")
            last = None
            for r in rows:
                pl = (r["place"] or {}).get(lang) or (r["place"] or {}).get("en")
                if pl and pl != last:
                    fh.write(f"\n[{pl}]\n"); last = pl
                sp = (r["speaker"] or {}).get(lang) or (r["speaker"] or {}).get("en")
                fh.write((f"{sp}: " if sp else "") + (r["text"].get(lang) or r["text"].get("en") or "") + "\n")
        files.append(f)
        timed = [(r, where[r["clip"]]) for r in rows if r.get("clip") in where and lengths.get(where[r["clip"]])]
        if timed:
            f = os.path.join(d, f"{story}{suf}.srt")
            t, n = 0.0, 0
            with open(f, "w", encoding="utf-8") as fh:
                for r, w in timed:
                    dur = lengths[w]; n += 1
                    sp = (r["speaker"] or {}).get(lang) or (r["speaker"] or {}).get("en")
                    fh.write(f"{n}\n{_srt_time(t)} --> {_srt_time(t + dur)}\n" + (f"{sp}: " if sp else "") +
                             (r["text"].get(lang) or r["text"].get("en") or "") + "\n\n")
                    t += dur
            files.append(f)
    return {"files": [{"path": f, "bundle": effect[0] if effect else "", "path_id": 0, "role": "derived"} for f in files],
            "counts": {"dialogue": 1}}
