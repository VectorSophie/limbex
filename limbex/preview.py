"""On-demand previews: a thumbnail per entity and its battle animation (the sprite-swap timeline decoded from the
game's compiled AnimationClips, with the sprites it shows). Cached under <app_dir>/previews and tied to the bundles
they came from, so a game update re-makes only what changed."""
import json
import struct
from collections import OrderedDict
from pathlib import Path

from . import characters, identities, kinds, unity

VERSION = 3  # bump when preview output changes: old cached previews are then ignored
RANK = ("Default", "Move", "S1", "S2", "S3", "Guard", "Evade", "Parrying", "Damaged", "Dead")


def clip_rank(name):
    if name.startswith("Recorded"):
        return (len(RANK) + 1, name)  # timeline recordings: last
    tail = name.rsplit("_", 1)[-1]
    return (RANK.index(tail) if tail in RANK else len(RANK), name)


def clip_frames(clip):
    """Sprite-swap timeline of a compiled AnimationClip: [(time, sprite pptr, renderer path hash)]."""
    tt = clip.read_typetree()
    b = tt["m_ClipBindingConstant"]
    sc = tt["m_MuscleClip"]["m_Clip"]["data"]["m_StreamedClip"]
    pptr = [g for g in b["genericBindings"] if g["isPPtrCurve"] and g["typeID"] == 212 and g["attribute"] == 0]
    if not pptr:
        return []
    raw = struct.pack(f"<{len(sc['data'])}I", *sc["data"])
    first = sc.get("curveCount", 0)  # discrete curves come after the continuous streamed ones
    i, keys, pre, mapping = 0, {}, {}, b["pptrCurveMapping"]
    while i + 8 <= len(raw):
        t, n = struct.unpack_from("<fI", raw, i); i += 8
        for _ in range(n):
            idx, _a, _b, _c, v = struct.unpack_from("<I4f", raw, i); i += 20
            j = idx - first
            if 0 <= j < len(pptr) and t != float("inf") and 0 <= int(v) < len(mapping):
                (pre if t < -1e30 else keys)[(max(t, 0.0), j)] = (mapping[int(v)], pptr[j]["path"])
    curves = {j for _, j in keys}
    keys.update({k: v for k, v in pre.items() if k[1] not in curves})  # single-pose clips: the pre-roll key is the pose
    return [(t, p, path) for (t, _), (p, path) in sorted(keys.items(), key=lambda kv: kv[0])]


def split_layers(frames):
    """Sprites one clip shows, split by renderer: the one with the most distinct sprites is the character's body
    (owned); any other renderer is someone else drawn alongside (a partner: referenced). -> (body, other) PPtr lists."""
    layers = {}
    for _, p, path in frames:
        layers.setdefault(path, {})[(p["m_FileID"], p["m_PathID"])] = p
    if not layers:
        return [], []
    main = max(layers, key=lambda k: len(layers[k]))
    return list(layers[main].values()), [p for k, v in layers.items() if k != main for p in v.values()]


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


def make_thumb(bundle, path_id, dst, size):
    o = _obj(bundle, path_id)
    if o is None:
        return None
    im = unity.read(o, lambda o: o.read().image)
    im.thumbnail((size, size))
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, compress_level=1)
    return dst


def make_anim(bundle, path_id, dst_dir, chars=None, me=()):
    """Clips of the body renderer, plus the other characters drawn in them (partners: [{lang: name}])."""
    root = _obj(bundle, path_id)
    if root is None:
        return {"clips": [], "bundles": [bundle], "partners": []}
    d = Path(dst_dir); d.mkdir(parents=True, exist_ok=True)
    clips, bundles = [], {bundle}
    reached = identities._reachable(root)
    c, partners = characters.Characters(chars or {}), {}
    for s, names in identities._clip_use(reached).values():
        role, who = identities.classify(identities._sheet(s)[1], names, False, c, me)
        if role == "partner":
            partners[who["en"]] = who
    for o in reached.values():
        if o.type.name != "AnimationClip":
            continue
        try:
            fr = clip_frames(o)
        except Exception:
            continue
        layers = {}
        for t, p, path in fr:
            layers.setdefault(path, []).append((t, p))
        if not layers:
            continue
        main = max(layers.values(), key=lambda v: len({x[1]["m_PathID"] for x in v}))  # the body renderer
        frames = []
        for t, p in sorted(main, key=lambda x: x[0]):
            s = identities._target(o, p["m_FileID"], p["m_PathID"])
            if s is None:
                frames.append({"t": round(t, 4), "file": None, "px": 0, "py": 0, "w": 0, "h": 0}); continue
            bundles.add(unity.CAB_MAP.get(s.assets_file.name.lower(), bundle))
            sd = s.read()
            f = d / f"{s.path_id & 0xffffffffffff:x}.png"
            if not f.exists():
                try:
                    sd.image.save(f, compress_level=1)
                except Exception:
                    frames.append({"t": round(t, 4), "file": None, "px": 0, "py": 0, "w": 0, "h": 0}); continue
            w, h = sd.m_Rect.width, sd.m_Rect.height
            frames.append({"t": round(t, 4), "file": str(f), "px": round(sd.m_Pivot.x * w, 1),
                           "py": round((1 - sd.m_Pivot.y) * h, 1), "w": int(w), "h": int(h)})
        clips.append({"name": o.peek_name(), "frames": frames})
    clips.sort(key=lambda c: clip_rank(c["name"]))
    return {"clips": clips, "bundles": sorted(b for b in bundles if isinstance(b, str)), "partners": [partners[k] for k in sorted(partners)]}


def _direct(fn, *a):
    return fn(*a)


def thumb(cat, kind, key, app_dir, size=256, run=_direct):
    """-> PNG path or None. `run(fn, *args)` lets the backend execute the work in its preview pool."""
    hit = cat.preview_get(kind, key, f"thumb@{VERSION}")
    if hit:
        return hit
    e = kinds.load(cat, kind, key)
    src = e and kinds.get(kind).thumb_source(cat, e)
    if not src:
        return None
    dst = str(Path(app_dir) / "previews" / kind / key / "thumb.png")
    f = run(make_thumb, src[0], src[1], dst, size)
    if f:
        cat.preview_put(kind, key, f"thumb@{VERSION}", f, [src[0]])
    return f


def anim(cat, kind, key, app_dir, run=_direct):
    hit = cat.preview_get(kind, key, f"anim@{VERSION}")
    if hit:
        return json.loads(Path(hit).read_text(encoding="utf-8"))
    e = kinds.load(cat, kind, key)
    src = e and kinds.get(kind).anim_source(cat, e)
    if not src:
        return {"clips": []}
    d = Path(app_dir) / "previews" / kind / key / "anim"
    chars, me = kinds.get(kind).partners_context(cat, e) if hasattr(kinds.get(kind), "partners_context") else ({}, [])
    r = run(make_anim, src[0], src[1], str(d), chars, me)
    out = {"clips": r["clips"], "partners": r.get("partners", [])}
    (d / "anim.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    cat.preview_put(kind, key, f"anim@{VERSION}", str(d / "anim.json"), r["bundles"])
    return out
