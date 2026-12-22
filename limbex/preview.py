"""On-demand previews: a thumbnail per entity and its battle animation (the sprite-swap timeline decoded from the
game's compiled AnimationClips, with the sprites it shows). Cached under <app_dir>/previews and tied to the bundles
they came from, so a game update re-makes only what changed."""
import json
import math
import os
import sys
import re
import struct
import zlib
from collections import OrderedDict
from pathlib import Path

from . import characters, identities, kinds, unity

VERSION = 48  # bump when preview output changes: old cached previews are then ignored
RANK = ("Default", "Move", "S1", "S2", "S3", "Guard", "Evade", "Parrying", "Damaged", "Dead")


def clip_rank(name):
    if name.startswith("Recorded"):
        return (len(RANK) + 1, name)  # timeline recordings: last
    tail = name.rsplit("_", 1)[-1]
    return (RANK.index(tail) if tail in RANK else len(RANK), name)


SIZES = {1: 3, 2: 4, 3: 3, 4: 3}  # Transform attributes: position, rotation (quaternion), scale, euler


def clip_tracks(tt):
    """A compiled AnimationClip's curves: ({(path hash, typeID, attribute): [f(t) per component]}, sprite swaps
    [(time, sprite pptr, renderer path hash)]). Curve indices run over every binding in order (AssetStudio's
    FindBinding): streamed floats, dense, constant, then the discrete sprite curves stored with the streamed keys."""
    b = tt["m_ClipBindingConstant"]
    slots = []  # curve index -> (binding, component)
    for g in b["genericBindings"]:
        n = SIZES.get(g["attribute"], 1) if g["typeID"] == 4 and not g["isPPtrCurve"] else 1
        slots += [(g, c) for c in range(n)]
    data = tt["m_MuscleClip"]["m_Clip"]["data"]
    sc = data["m_StreamedClip"]
    keys = {}  # curve index -> [(t, a, b, c, v)]
    raw = struct.pack(f"<{len(sc['data'])}I", *sc["data"])
    i = 0
    while i + 8 <= len(raw):
        t, n = struct.unpack_from("<fI", raw, i); i += 8
        for _ in range(n):
            idx, a, bb, c, v = struct.unpack_from("<I4f", raw, i); i += 20
            if t != float("inf"):
                keys.setdefault(idx, []).append((max(t, 0.0) if t < -1e30 else t, a, bb, c, v, t < -1e30))
    floats, sprites, pre = {}, {}, {}

    def add(idx, f):
        if idx < len(slots) and not slots[idx][0]["isPPtrCurve"]:
            g, comp = slots[idx]
            fs = floats.setdefault((g["path"], g["typeID"], g["attribute"]), [None] * SIZES.get(g["attribute"], 1) if g["typeID"] == 4 else [None])
            fs[comp] = f
    mapping = b["pptrCurveMapping"]
    for idx, ks in keys.items():
        g = slots[idx][0] if idx < len(slots) else None
        if g is not None and g["isPPtrCurve"]:
            if g["typeID"] == 212 and g["attribute"] == 0:
                for t, *_, v, is_pre in ks:
                    if 0 <= int(v) < len(mapping):
                        (pre if is_pre else sprites)[(t, idx)] = (mapping[int(v)], g["path"])
            continue
        real = sorted(k[:5] for k in ks if not k[5]) or sorted(k[:5] for k in ks)

        def hermite(t, real=real):
            k = real[0]
            for x in real:
                if x[0] <= t:
                    k = x
            dt = max(t - k[0], 0.0)
            return ((k[1] * dt + k[2]) * dt + k[3]) * dt + k[4]
        add(idx, hermite)
    first = sc.get("curveCount", 0)
    dc = data.get("m_DenseClip") or {}
    nc, arr = dc.get("m_CurveCount", 0), dc.get("m_SampleArray") or []
    for k in range(nc):
        def dense(t, k=k):
            f = (t - dc["m_BeginTime"]) * dc["m_SampleRate"]
            n = dc["m_FrameCount"]
            a = min(max(int(f), 0), n - 1); b2 = min(a + 1, n - 1); w = min(max(f - a, 0.0), 1.0)
            return arr[a * nc + k] * (1 - w) + arr[b2 * nc + k] * w
        add(first + k, dense)
    for k, v in enumerate((data.get("m_ConstantClip") or {}).get("data") or []):
        add(first + nc + k, lambda t, v=v: v)
    curves = {j for _, j in sprites}
    sprites.update({k: v for k, v in pre.items() if k[1] not in curves})  # single-pose clips: the pre-roll key is the pose
    return floats, [(t, p, path) for (t, _), (p, path) in sorted(sprites.items(), key=lambda kv: kv[0])]


def clip_frames(clip):
    """Sprite-swap timeline of a compiled AnimationClip: [(time, sprite pptr, renderer path hash)]."""
    return clip_tracks(clip.read_typetree())[1]


_ENVS = OrderedDict()


def _env(bundle):
    """Keep the last bundle open per process (neighbouring requests usually share it); one, not more: an idle worker
    holding two big bundles kept ~1 GB."""
    if bundle not in _ENVS:
        if _ENVS:
            _ENVS.clear()
            unity.release_memory()  # evicted environments are cycles: without this they pile up until gc runs
        _ENVS[bundle] = unity.load(bundle)
    return _ENVS[bundle]


def _obj(bundle, path_id):
    return next((o for o in _env(bundle).objects if o.path_id == path_id), None)


def _renderer_sprites(root, limit=400):
    """The sprites a prefab's SpriteRenderers show by default, walking its transform hierarchy only: what a
    thumbnail needs, without reading every sprite of a shared bundle or loading the dependency tree."""
    out, st, seen = [], [root], set()
    while st and len(seen) < limit:
        o = st.pop()
        if o is None or o.path_id in seen:
            continue
        seen.add(o.path_id)
        try:
            go = o.read()
            for cp in go.m_Component:
                c = cp.component if hasattr(cp, "component") else cp
                x = c.read()
                name = type(x).__name__
                if name == "SpriteRenderer" and x.m_Sprite.m_PathID:
                    try:
                        out.append(x.m_Sprite.deref())
                    except Exception:  # its sprite lives in a bundle the user doesn't have
                        pass
                elif name in ("Transform", "RectTransform"):
                    st += [ch.read().m_GameObject.deref() for ch in x.m_Children]
        except Exception:
            continue
    return out


def _animator_sprites(root, limit=400):
    """Renderers an Animator drives start empty: the first sprite of its idle (else default, else first) clip. One
    controller and one clip read, not the dependency tree (an NPC's thumbnail took 4 GB that way)."""
    st, seen = [root], set()
    while st and len(seen) < limit:
        o = st.pop()
        if o is None or o.path_id in seen:
            continue
        seen.add(o.path_id)
        try:
            for cp in o.read().m_Component:
                c = cp.component if hasattr(cp, "component") else cp
                x = c.read()
                name = type(x).__name__
                if name == "Animator" and x.m_Controller.m_PathID:
                    ctrl = x.m_Controller.deref()
                    clips = [p.deref() for p in ctrl.read().m_AnimationClips if p.m_PathID]
                    rank = lambda k: (0 if "idle" in (k.peek_name() or "").lower() else 1 if "default" in (k.peek_name() or "").lower() else 2)  # noqa: E731
                    for clip in sorted([k for k in clips if k is not None], key=rank)[:3]:
                        fr = clip_tracks(clip.read_typetree())[1]
                        for _, p, _ in sorted(fr, key=lambda q: q[0])[:1]:
                            s = identities._target(clip, p["m_FileID"], p["m_PathID"])
                            if s is not None:
                                return [s]
                elif name in ("Transform", "RectTransform"):
                    st += [ch.read().m_GameObject.deref() for ch in x.m_Children]
        except Exception:
            continue
    return []


def make_thumb(bundle, path_id, dst, size):
    o = _obj(bundle, path_id)
    if o is not None and o.type.name == "GameObject":  # a prefab without card art: its largest sprite stands in
        # its own bundle's sprites first: walking every reference loads the whole dependency tree (two new enemies'
        # thumbnails took 2.5 GB each that way on a laptop); only a bundle without sprites needs the walk
        sps = _renderer_sprites(o) or _animator_sprites(o) or [x for x in identities._reachable(o).values() if x.type.name == "Sprite"]
        o = max(sps, key=lambda x: (lambda r: r.width * r.height)(x.read().m_Rect), default=None)
    if o is None:
        return None
    im = unity.read(o, lambda o: o.read().image)
    im.thumbnail((size, size))
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, compress_level=1)
    return dst


ENABLED, ACTIVE = 3305885265, 2086281974  # crc32 of m_Enabled, m_IsActive


def place(chain, t, floats):
    """World position, scale and visibility of chain[0] relative to the animator (chain: node, parent, ... below the
    animator's own transform; each {hash, pos, scale, rot (degrees), active}); curves override the prefab's values."""
    def cur(h, typ, attr, comp, default):
        fs = floats.get((h, typ, attr))
        return fs[comp](t) if fs and comp < len(fs) and fs[comp] else default
    x = y = 0.0
    sx = sy = 1.0
    on = True
    for n in chain:
        h = n["hash"]
        lx, ly = cur(h, 4, 1, 0, n["pos"][0]), cur(h, 4, 1, 1, n["pos"][1])
        ax, ay = cur(h, 4, 3, 0, n["scale"][0]), cur(h, 4, 3, 1, n["scale"][1])
        a = math.radians(cur(h, 4, 4, 2, n["rot"]))
        x, y = lx + math.cos(a) * ax * x - math.sin(a) * ay * y, ly + math.sin(a) * ax * x + math.cos(a) * ay * y
        sx, sy = sx * ax, sy * ay
        on = on and cur(h, 1, ACTIVE, 0, 1.0 if n["active"] else 0.0) > 0.5
    return (x, y), (sx, sy), on


def _nodes(animator):
    """{path hash: (chain for place(), SpriteRenderer or None, depth-first index)} under an Animator's GameObject."""
    go = animator.m_GameObject.read()
    top = next(c.component.read() for c in go.m_Component if c.component.type.name == "Transform")
    out = []

    def walk(tr, rel, chain):
        for ch in tr.m_Children:
            ct = ch.read(); g = ct.m_GameObject.read()
            path = f"{rel}/{g.m_Name}" if rel else g.m_Name
            q = ct.m_LocalRotation
            node = {"hash": zlib.crc32(path.encode()), "name": g.m_Name, "pos": (ct.m_LocalPosition.x, ct.m_LocalPosition.y),
                    "scale": (ct.m_LocalScale.x, ct.m_LocalScale.y), "rot": math.degrees(2 * math.atan2(q.z, q.w)),
                    "active": bool(g.m_IsActive)}
            sr = next((c.component.read() for c in g.m_Component if c.component.type.name == "SpriteRenderer"), None)
            out.append((node["hash"], ([node] + chain, sr, len(out))))
            walk(ct, path, [node] + chain)
    walk(top, "", [])
    return dict(out)


def _up_chain(go):
    """Static place() nodes from a GameObject's own transform up to (not including) the prefab root."""
    out = []
    tr = next(c.component.read() for c in go.m_Component if c.component.type.name in ("Transform", "RectTransform"))
    while tr.m_Father.m_PathID:
        q = tr.m_LocalRotation
        out.append({"hash": None, "pos": (tr.m_LocalPosition.x, tr.m_LocalPosition.y), "scale": (tr.m_LocalScale.x, tr.m_LocalScale.y),
                    "rot": math.degrees(2 * math.atan2(q.z, q.w)), "active": True})
        tr = tr.m_Father.read()
    return out


def view_placer(reached):
    """placer(bound object id, clip id, t) -> ((x, y), (sx, sy), sorting) of the clip's main renderer in root units: its
    place inside the bound Animator (the clip's own curves) composed with the Animator's transforms up to the root.
    shortcut: other tracks moving shared parents (pivots, cameras) are left out: they move body and layers together."""
    by_id, cache = {o.path_id: o for o in reached.values()}, {}

    def placer(bid, cid, t):
        if (bid, cid) not in cache:
            try:
                an, clip = by_id[bid].read(), by_id[cid]
                tree = _nodes(an)
                floats, fr = clip_tracks(clip.read_typetree())
                paths = {}
                for _, p, path in fr:
                    paths.setdefault(path, set()).add(p["m_PathID"])
                main = max(paths, key=lambda k: len(paths[k])) if paths else None
                chain = (tree[main][0] if main in tree else []) + _up_chain(an.m_GameObject.read())
                sr = tree[main][1] if main in tree else None
                order = (getattr(sr, "m_SortingLayer", 0), sr.m_SortingOrder) if sr is not None else (0, 0)
                cache[(bid, cid)] = (chain, floats, order)
            except Exception:
                cache[(bid, cid)] = None
        hit = cache[(bid, cid)]
        if hit is None:
            return None
        xy, sxy, _ = place(hit[0], t, hit[1])
        return xy, sxy, hit[2]
    return placer


def make_anim(bundle, path_id, dst_dir, chars=None, me=(), sinners=None, nn=None, view_action=None):
    """Clips of the body renderer, plus the other characters drawn in them (partners: [{lang: name}])."""
    root = _obj(bundle, path_id)
    if root is None:
        return {"clips": [], "bundles": [bundle], "partners": []}
    d = Path(dst_dir); d.mkdir(parents=True, exist_ok=True)
    clips, bundles = [], {bundle}
    parsed = {}  # AnimationClip typetrees the reference walk already parsed
    reached = identities._reachable(root, parsed)
    c, partners = characters.Characters(chars or {}), {}
    for s, names in identities._clip_use(reached).values():
        role, who = identities.explain(identities._sheet(s)[1], names, False, c, me, sinners, nn)[:2]
        if role == "partner":
            partners[who["en"]] = who
    trees = []
    for o in reached.values():
        if o.type.name == "Animator":
            try:
                trees.append(_nodes(o.read()))
            except Exception:
                pass

    def sprite_png(o, p):
        return sprite_file(identities._target(o, p["m_FileID"], p["m_PathID"]))

    done = {}

    def sprite_file(s):  # each distinct sprite read and measured once (clips share most of their sprites)
        if s is None:
            return None
        k = identities._key(s)
        if k not in done:
            done[k] = _sprite_file(s)
        return dict(done[k]) if done[k] else None

    def _sprite_file(s):
        bundles.add(unity.CAB_MAP.get(s.assets_file.name.lower(), bundle))
        sd = s.read()
        f = d / f"{s.path_id & 0xffffffffffff:x}.png"
        if not f.exists():
            try:
                sd.image.save(f, compress_level=1)
            except Exception:
                return None
        w, h = sd.m_Rect.width, sd.m_Rect.height
        from PIL import Image
        iw, ih = Image.open(f).size  # atlas sprites are stored trimmed: the PNG is the textureRect, not the whole rect
        off = getattr(getattr(sd, "m_RD", None), "textureRectOffset", None)
        ox, oy = (off.x, off.y) if off is not None and (iw, ih) != (int(w), int(h)) else (0.0, 0.0)
        # pivot measured from the saved image's top-left (offset is from the rect's bottom-left)
        return {"file": str(f), "px": round(sd.m_Pivot.x * w - ox, 1), "py": round((1 - sd.m_Pivot.y) * h - (h - oy - ih), 1),
                "w": iw, "h": ih, "ppu": sd.m_PixelsToUnits or 100}
    blank = {"file": None, "px": 0, "py": 0, "w": 0, "h": 0}
    for o in reached.values():
        if o.type.name != "AnimationClip":
            continue
        try:
            floats, fr = clip_tracks(parsed.get(identities._key(o)) or o.read_typetree())
        except Exception:
            continue
        layers = {}
        for t, p, path in fr:
            layers.setdefault(path, []).append((t, p))
        if not layers:
            continue
        main = max(layers, key=lambda k: len({x[1]["m_PathID"] for x in layers[k]}))  # the body renderer
        frames, ppu = [], 100
        for t, p in sorted(layers[main], key=lambda x: x[0]):
            im = sprite_png(o, p)
            if im:
                ppu = im.pop("ppu")
            frames.append(dict(im or blank, t=round(t, 4)))
        clip = {"name": o.peek_name(), "id": o.path_id, "frames": frames, "ppu": ppu}
        tree = max(trees, key=lambda tr: sum(k in tr for k in layers), default={})
        if main in tree:  # renderer names: what a body part (part_views) lists
            clip["body"] = tree[main][0][0]["name"]
        if main in tree and len(layers) > 1:  # every other renderer the clip drives, placed relative to the body
            end = max([x[0] for x in fr] + [0.0]) + 0.15
            body_chain, body_sr, body_i = tree[main]
            extra = []
            for path, keys in layers.items():
                if path == main or path not in tree:
                    continue
                chain, sr, i = tree[path]
                keys = sorted(keys, key=lambda x: x[0])
                ims = [sprite_png(o, p) for _, p in keys]
                # before its first swap a renderer shows its own sprite (often none: the layer is hidden until then)
                try:
                    dflt = sprite_file(sr.m_Sprite.deref()) if sr is not None and sr.m_Sprite.m_PathID else None
                except Exception:  # its sprite lives in a bundle the user doesn't have
                    dflt = None
                lf = []
                for step in range(int(end * 30) + 1):  # 30 fps: positions move between sprite swaps
                    t = step / 30
                    k = max((j for j, (kt, _) in enumerate(keys) if kt <= t), default=None)
                    (lx, ly), (lsx, lsy), on = place(chain, t, floats)
                    (bx, by), (bsx, bsy), _ = place(body_chain, t, floats)
                    en = floats.get((path, 212, ENABLED))
                    on = on and (en[0](t) > 0.5 if en and en[0] else bool(sr is None or sr.m_Enabled))
                    im = dict((ims[k] if k is not None else dflt) or blank); im.pop("ppu", None)
                    # in the body sprite's pixels: the body's own parents scale it and its siblings alike
                    lf.append(dict(im, t=round(t, 4), on=on, dx=round((lx - bx) / (bsx or 1) * ppu, 1), dy=round((ly - by) / (bsy or 1) * ppu, 1),
                                   sx=round(lsx / (bsx or 1), 3), sy=round(lsy / (bsy or 1), 3)))
                order = (sr.m_SortingOrder if sr else 0, i)
                extra.append((order, lf, chain[0]["name"]))
            body_order = (body_sr.m_SortingOrder if body_sr else 0, body_i)
            clip["layers"] = [{"front": order > body_order, "frames": lf, "name": nm} for order, lf, nm in sorted(extra, key=lambda x: x[0])]
        clips.append(clip)
    from . import framemotion  # the third representation: frame objects switched by m_IsActive (framemotion.py)
    comp = framemotion.motion_component(reached)
    pv = part_views(root, reached)
    slots = framemotion.motion_roots(comp, root) if comp is not None else {}
    if comp is not None and not slots and clips:
        comp = None  # slots name no objects and sprite swaps animate it: an identity-style prefab, not frame objects
    if comp is not None:
        ac = [o for o in reached.values() if o.type.name == "AnimationClip"]
        if not slots:
            slots = framemotion.derive_roots(ac, max(trees, key=len, default={}), lambda tt: clip_tracks(tt)[0], ACTIVE)
        roots = set().union(*slots.values()) if slots else set()
        tree = max(trees, key=lambda tr: (sum(h in tr for h in roots), len(tr)), default={})
        controller = set()
        for o in reached.values():  # the root Animator's own clips (Default, Move, Damaged...)
            if o.type.name == "Animator":
                try:
                    a = o.read()
                    if a.m_GameObject.m_PathID == root.path_id or a.m_GameObject.read().m_Name.endswith("Appearance"):
                        controller |= {c.read().m_Name for c in a.m_Controller.read().m_AnimationClips}
                except Exception:
                    pass
        have = {c["name"] for c in clips}
        fm = framemotion.clips([o for o in reached.values() if o.type.name == "AnimationClip" and o.peek_name() not in have],
                               tree, slots, sprite_file, place, lambda tt: clip_tracks(tt)[0], ENABLED, controller)
        clips += framemotion.name_actions(fm, framemotion.timeline_slots(reached))
    clips.sort(key=lambda c: clip_rank(c["name"]))
    from . import animset  # actions from the prefab's motion slots; the old name-based grouping where it has none
    if view_action:  # an E.G.O view (sequences per timeline set) or its corroded unit (its own clips)
        seq = animset.view_sequences(reached, clips, view_action, view_placer(reached)) if view_action != "Corroded" else []
        raw = [dict(c, name=f"{view_action}/{c['name']}", **({} if view_action == "Corroded" else {"group": "clips"})) for c in clips]
        return {"clips": seq + raw, "bundles": sorted(b for b in bundles if isinstance(b, str)), "partners": []}
    clips += animset.sequences(reached, clips) or skill_timelines(reached, {c["name"]: c for c in clips})
    if comp is not None:  # part states over every clip whose layers the part map names (sequences included)
        clips = framemotion.with_states(clips, pv)
    return {"clips": clips, "bundles": sorted(b for b in bundles if isinstance(b, str)), "partners": [partners[k] for k in sorted(partners)],
            "parts": pv, "transitions": transition_objects(reached)}


MOTION = re.compile(r"_((?:Default|Move|Damaged|Evade|Guard|Dead|Parrying|DuelWin|S\d+|Special\d*)(?:_(?:Right|Left))?)$")
TRANSITION = re.compile(r"PhaseChange|_Change(?:_|$)|Fx_Char_Transform", re.I)


def transition_objects(reached):
    """Names of phase-change / transformation effect objects a prefab holds (FX_Mon_Cp3_Cromer_Change, PhaseChange...):
    what the assets provide for a transition. Most are FX overlays the preview doesn't draw; the export carries them."""
    out = set()
    for o in reached.values():
        if o.type.name == "GameObject":
            n = o.peek_name() or ""
            if TRANSITION.search(n):
                out.add(re.sub(r"(_ani)?( \(\d+\))?$", "", n))
    return sorted(out)


def part_views(root, reached):
    """Body parts of a multipart prefab: [{id, normal: [renderer names], destroy: [...], slots / destroy_slots}] (slots:
    part_spineInfo, present even on prefabs whose motions don't use Spine, isSpineAnim 0)
    from its partsViewInfo / part_spineInfo (the game's own map of part id -> what draws it, whole and destroyed)."""
    def names(refs):
        out = []
        for x in refs or []:
            t = reached.get(x.get("m_PathID")) or root.assets_file.objects.get(x.get("m_PathID")) if isinstance(x, dict) else None
            try:
                n = t.read().m_Name if t is not None else None
            except Exception:
                n = None
            if n and n not in out:
                out.append(n)
        return out
    parts = {}
    for o in reached.values():
        if o.type.name != "MonoBehaviour":
            continue
        try:
            t = o.read_typetree()
        except Exception:
            continue
        for pv in t.get("partsViewInfo") or []:
            p = parts.setdefault(int(pv["partsId"]), {"id": int(pv["partsId"]), "normal": [], "destroy": []})
            p["normal"] += names(pv.get("part_normal")) + names(pv.get("part_normal_phase"))
            p["destroy"] += names(pv.get("part_destroy")) + names(pv.get("part_destroy_phase"))
        for sp in t.get("part_spineInfo") or []:
            p = parts.setdefault(int(sp["partID"]), {"id": int(sp["partID"]), "normal": [], "destroy": []})
            p["slots"] = [s.get("partSlots") or s.get("partSlot") for s in (sp.get("slotInfo_Normal") or []) + (sp.get("slotInfo_Normal_Phase") or [])]
            p["destroy_slots"] = [s.get("partSlots") or s.get("partSlot") for s in (sp.get("slotInfo_Destroy") or []) + (sp.get("slotInfo_Destroy_Phase") or [])]
    return sorted(parts.values(), key=lambda p: p["id"])


SKILL_FPS = 30


def skill_timelines(reached, body):
    """Her skills as the game plays them: TimelineAssets (one per coin: <skill>_Timeline_<n>, chained in order) ->
    playable clips. The body comes from each animation-track segment of a body clip (clip-in + elapsed x time
    scale); effects are the objects EffectActivate tracks switch on, with their windows. Particle systems (most
    skill effects) aren't drawn yet: they are listed so the UI can show their timing."""
    import re
    from . import timeline
    dirs = [o for o in reached.values() if o.type.name == "PlayableDirector"]
    if not dirs or not body:
        return []
    groups = {}
    for o in reached.values():
        if o.type.name == "MonoBehaviour" and identities._cls(o) == "TimelineAsset":
            name = o.peek_name() or ""
            m = re.match(r"^(.*_Timeline)_(\d+)$", name)
            groups.setdefault(m[1] if m else name, []).append((int(m[2]) if m else 0, o))
    out = []
    for name, tls in sorted(groups.items()):
        segs, effects, at = [], [], 0.0
        for _, o in sorted(tls, key=lambda x: x[0]):
            try:
                t = timeline.read(o, dirs[0], identities._target, identities._cls, identities._path)
            except Exception:
                continue
            for tr in t["tracks"]:
                for c in tr["clips"]:
                    if tr["type"] == "AnimationTrack" and c.get("clip") in body:
                        segs.append((at + c["start"], c["duration"], c["clip_in"], c["time_scale"] or 1, body[c["clip"]]["frames"]))
                    elif c.get("target"):
                        effects.append({"t": round(at + c["start"], 3), "d": round(c["duration"], 3), "target": c["target"]})
            at += t["duration"]
        if not segs:
            continue
        frames, last, cache = [], None, {}
        from .animset import _at
        for step in range(int(at * SKILL_FPS) + 1):
            T = step / SKILL_FPS
            seg = max((sg for sg in segs if sg[0] <= T < sg[0] + sg[1]), key=lambda sg: sg[0], default=None)
            if seg:
                local = seg[2] + (T - seg[0]) * seg[3]
                last = _at(seg[4], local, cache) or (seg[4][0] if seg[4] else last)
            if last:  # between segments the body holds its last pose
                frames.append(dict(last, t=round(T, 4)))
        out.append({"name": name, "timeline": True, "frames": frames, "effects": sorted(effects, key=lambda e: e["t"])})
    return out


def _direct(fn, *a):
    return fn(*a)


def thumb(cat, kind, key, app_dir, size=256, run=_direct, variant="ut1"):
    """-> PNG path or None (variant: "ut1" / "ut3" card art). `run(fn, *args)` lets the backend execute the work in
    its preview pool."""
    tag = f"thumb@{VERSION}" + ("" if variant == "ut1" else f":{variant}")
    hit = cat.preview_get(kind, key, tag)
    if hit:
        return hit
    return run(build_thumb, cat.path, kind, key, str(app_dir), size, variant)


_WCAT = {}


def _worker_cat(path):
    """A preview worker's own connection to the catalog (WAL: reads never wait for the backend's writes)."""
    from .catalog import Catalog
    if path not in _WCAT:
        _WCAT[path] = Catalog(path)
    return _WCAT[path]


def build_thumb(cat_path, kind, key, app_dir, size=256, variant="ut1"):
    """Worker: find the card art (some kinds open a bundle for that: map composites) and render it. Everything that
    parses a bundle runs here, never in the backend process, whose threads answer the window."""
    cat = _worker_cat(cat_path)
    tag = f"thumb@{VERSION}" + ("" if variant == "ut1" else f":{variant}")
    e = kinds.load(cat, kind, key)
    src = e and kinds.get(kind).thumb_source(cat, e, variant)
    if not src:
        return None
    dst = str(Path(app_dir) / "previews" / kind / key / ("thumb.png" if variant == "ut1" else f"thumb_{variant}.png"))
    f = make_thumb(src[0], src[1], dst, size)
    if f:
        cat.preview_put(kind, key, tag, f, [src[0]])
    return f


def anim(cat, kind, key, app_dir, run=_direct):
    """Preview animation data, its actions labelled: curated annotations over the game's own skill names (not cached:
    a curated file edit shows at once)."""
    from . import curated
    raw = _anim(cat, kind, key, app_dir, run)
    e = kinds.load(cat, kind, key)
    motions = dict(e.data.get("motions") or {}) if e else None
    if e and "motion_skills" in e.data:  # enemies: a skill slot in the prefab that none of its units' skills plays
        for c in raw.get("clips", []):
            a = c.get("action") or ""
            if a[:1] == "S" and a[1:].isdigit() and a not in motions:
                motions[a] = {"en": f"{a} (no skill uses it)", "kr": f"{a} (사용하는 스킬 없음)", "jp": f"{a} (使用スキルなし)"}
    lab = curated.annotate(raw.get("clips", []), curated.load(kind, key), motions)
    return dict(raw, clips=lab["clips"], params=lab["params"], stale=lab["stale"])


def _state_label(v, types):
    if v == "Intact":
        return {"en": "Intact", "kr": "온전", "jp": "無傷"}
    if v == "All destroyed":
        return {"en": "All destroyed", "kr": "전부 파괴", "jp": "全部位破壊"}
    pid = v.split()[0]
    t = types.get(int(pid)) if pid.isdigit() else None
    return {"en": f"{t or pid} destroyed", "kr": f"{t or pid} 파괴", "jp": f"{t or pid} 破壊"}


def cached_anim(cat, kind, key):
    """The preview clips if already built (no work), else None."""
    hit = cat.preview_get(kind, key, f"anim@{VERSION}")
    try:
        return json.loads(Path(hit).read_text(encoding="utf-8"))["clips"] if hit else None
    except (OSError, ValueError, KeyError):
        return None


def _anim(cat, kind, key, app_dir, run=_direct):
    hit = cat.preview_get(kind, key, f"anim@{VERSION}")
    if hit:
        return json.loads(Path(hit).read_text(encoding="utf-8"))
    return run(build_anim, cat.path, kind, key, str(app_dir))


def build_anim(cat_path, kind, key, app_dir):
    """Worker: the whole preview build (every source, assembled stills) in one preview worker."""
    return _build_anim(_worker_cat(cat_path), kind, key, app_dir)


def _build_anim(cat, kind, key, app_dir, run=_direct):
    e = kinds.load(cat, kind, key)
    mod = kinds.get(kind)
    d = Path(app_dir) / "previews" / kind / key / "anim"
    srcs = (mod.anim_sources(cat, e) if hasattr(mod, "anim_sources") else
            [(*src[:2], None, None)] if (src := mod.anim_source(cat, e)) else []) if e else []
    still = mod.pose_clips(cat, e, str(d)) if e and hasattr(mod, "pose_clips") else None
    if still is not None:  # stills a kind assembles itself (story characters' expressions)
        out = {"clips": still, "partners": []}
        (d / "anim.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        cat.preview_put(kind, key, f"anim@{VERSION}", str(d / "anim.json"), [])
        return out
    if not srcs:  # several prefabs: E.G.O (a view per skill, the corroded unit), identities' alternate forms
        return {"clips": []}
    ctx = mod.partners_context(cat, e) if hasattr(mod, "partners_context") else (None, (), None, None)
    made = [(b, pid, action, form, run(make_anim, b, pid, str(d), *ctx, action)) for b, pid, action, form in srcs]
    forms = [f for *_, f, r in made if f and r["clips"]]
    clips, bundles, partners, parts, trans = [], set(), [], {}, {}
    unify = getattr(mod, "UNIFY_FORM_CLIPS", False) and len(forms) > 1
    flabs = {"labels": mod.form_labels(e)} if hasattr(mod, "form_labels") else {}
    for b, pid, action, form, r in made:
        if unify:  # phases name clips after their own prefab (RealDon_1p_Default, RealDon_2p_Default): the motion is the action
            r["clips"] = [dict(c, action=m[1]) if not c.get("action") and (m := MOTION.search(c["name"])) else c for c in r["clips"]]
        bundles |= set(r["bundles"]); partners += [p for p in r.get("partners", []) if p not in partners]
        if r.get("parts"):
            parts[form or ""] = r["parts"]
        if r.get("transitions"):
            trans[form or ""] = r["transitions"]
        clips += [c if not form else dict(c, name=f"{form}/{c['name']}" if not c.get("action") else c["name"],
                                          variant=" · ".join(x for x in (form, c.get("variant")) if x),
                                          choice=[form, *c.get("choice", [])], params=[dict({"name": "form", "values": forms}, **flabs), *c.get("params", [])])
                  for c in r["clips"]]
    types = {int(k): v for k, v in json.loads(cat.meta("enemy_part_types") or "{}").items()}  # the game's part table
    types.update({p["id"]: p.get("type") for ps in ((e.data.get("parts") or {}).values() if e else []) for p in ps})
    for c in clips:  # part states: readable labels from the entity's part types
        for p in c.get("params", []):
            if p["name"] == "state" and not p.get("labels"):
                p["labels"] = {v: _state_label(v, types) for v in p["values"]}
    r = {"clips": clips, "bundles": sorted(bundles), "partners": partners}
    used = {ly["part"] for c in clips for ly in c.get("layers") or [] if ly.get("part") is not None}
    out = {"clips": r["clips"], "partners": r.get("partners", []), **({"parts": parts} if parts else {}), **({"transitions": trans} if trans else {}),
           **({"part_labels": {str(p): types.get(p) or str(p) for p in used}} if used else {})}
    lost = [f for *_, f, r in made if f and not r["clips"]]  # forms that render nothing here (frame-object motions): exported, not previewed
    if lost:
        out["unpreviewable"] = lost
    (d / "anim.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    cat.preview_put(kind, key, f"anim@{VERSION}", str(d / "anim.json"), r["bundles"])
    return out


PEAKS = {}  # Windows: peak working set / peak private bytes of this worker (MB), for the backend's log


def worker_mb():
    """This process's memory in MB: private bytes on Windows (what its heap holds on to), resident set elsewhere."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t), ("PrivateUsage", ctypes.c_size_t)]
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.GetCurrentProcess.restype = wintypes.HANDLE  # a 64-bit pseudo-handle: the default int truncated it
            k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
            k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
            m = PMC(); m.cb = ctypes.sizeof(PMC)
            if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(m), m.cb):
                return 0.0
            PEAKS.update(pid=os.getpid(), ws=round(m.PeakWorkingSetSize / 2**20), private=round(m.PeakPagefileUsage / 2**20))
            return m.PrivateUsage / 2**20
        return int(open("/proc/self/statm").read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20
    except (OSError, AttributeError, ValueError):
        return 0.0


def run_task(fn, *a):
    """Worker entry: run a preview task, then report this worker's memory (the backend recycles a worker that grew
    past its share)."""
    r, mb = fn(*a), worker_mb()
    if PEAKS:
        mb = (mb, dict(PEAKS))
    unity.trim_working_set()  # the bundle stays open (and cached on standby), its pages count as available again
    return r, mb
