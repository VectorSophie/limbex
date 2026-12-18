"""Animation sets: what an entity can play (actions), the variants each action really has, and one sequence per
(action, variant) sampled for playback and assembled-frame export alike.

Discovery comes from the game's own references: the prefab's CharacterAppearance.motionList (motion slot -> the
timelines it plays, one per coin) and each timeline's GroupTracks (top-level groups = alternatives the game picks
between at run time: Index Yi Sang's normal / Phase2 sets, Ahab's Normal / Upgrade...). Names only label what the
data already shows; curated labels (limbex/curated) annotate, they never decide what exists.
"""
from . import identities, timeline

FPS = 30
SLOTS = {1: "Dead", 2: "Evade", 3: "Guard", 5: "Move", 17: "Parrying", 19: "ParryingRange", 20: "Special1",
         21: "Special2", 22: "Special3", 23: "ParryingLose", 37: "DuelWin", 43: "DuelTie", 45: "Retreat", 48: "Reload",
         49: "RoundEnd", **{7 + i: f"S{i + 1}" for i in range(10)}, **{24 + i: f"S{i + 11}" for i in range(3)}}
GROUP = {"Move": "idle/move", "Evade": "defense", "Guard": "defense", "Parrying": "defense", "ParryingRange": "defense",
         "ParryingLose": "reactions", "Dead": "reactions", "DuelTie": "reactions"}  # S<n>: skills; the rest: extra


def slot_name(detail):
    return SLOTS.get(detail, f"Motion{detail}")


def slot_group(name):
    return "skills" if name[1:].isdigit() and name[0] == "S" else GROUP.get(name, "extra")


def motion_slots(reached):
    """[(slot detail, [TimelineAsset objects in coin order])] from the prefab's CharacterAppearance motionList."""
    out = []
    for o in reached.values():
        if o.type.name != "MonoBehaviour":
            continue
        try:
            t = o.read_typetree()
        except Exception:
            continue
        for m in t.get("motionList") or []:
            tls = [identities._target(o, r.get("m_FileID", 0), r.get("m_PathID", 0)) for r in m.get("timelineAssets") or []
                   if isinstance(r, dict) and r.get("m_PathID")]
            tls = [x for x in tls if x is not None]
            if tls:
                out.append((m.get("_motiondetail"), tls))
    return out


def _top(group):
    return group.split("/", 1)[0] if group else None


def _lookup(body, name, cid):
    return body["by_id"].get(cid) or body["by_name"].get(name)


def _index(clips):
    return {"by_id": {c["id"]: c for c in clips if "id" in c}, "by_name": {c["name"]: c for c in clips}}


def _sample(segs, at, body):
    """Body frames and the used clips' own layers at FPS over [0, at). segs: (start, duration, clip_in, scale, clip)."""
    frames, last = [], None
    layer_tracks = {}  # (clip, layer index) -> frames
    n = int(at * FPS) + 1
    for step in range(n):
        T = step / FPS
        seg = max((sg for sg in segs if sg[0] <= T < sg[0] + sg[1]), key=lambda sg: sg[0], default=None)
        if seg:
            start, _, clip_in, ts, clip = seg
            name = clip["name"]
            local = clip_in + (T - start) * ts
            fr = clip["frames"]
            last = max((f for f in fr if f["t"] <= local), key=lambda f: f["t"], default=fr[0] if fr else last)
            for i, ly in enumerate(clip.get("layers") or []):
                g = max((f for f in ly["frames"] if f["t"] <= local), key=lambda f: f["t"], default=None)
                layer_tracks.setdefault((name, i), {"front": ly.get("front"), "frames": [None] * n})["frames"][step] = g
        if last:  # between segments the body holds its last pose
            frames.append(dict(last, t=round(T, 4)))
    layers = []
    for lt in layer_tracks.values():
        lf = [dict(g, t=round(s / FPS, 4)) if g else {"t": round(s / FPS, 4), "on": False, "file": None}
              for s, g in enumerate(lt["frames"])]
        layers.append({"front": lt["front"], "frames": lf})
    return frames, layers


def sequences(reached, clips):
    """One playable clip per (action, variant), from motionList slots. clips: make_anim's preview clips."""
    dirs = [o for o in reached.values() if o.type.name == "PlayableDirector"]
    slots = motion_slots(reached)
    if not dirs or not slots or not clips:
        return []
    body = _index(clips)
    out, seen = [], set()
    for detail, tls in slots:
        name = slot_name(detail)
        if name in seen:  # several appearance components can repeat a slot
            continue
        seen.add(name)
        reads = []
        for o in tls:
            try:
                reads.append(timeline.read(o, dirs[0], identities._target, identities._cls, identities._path))
            except Exception:
                continue
        groups = sorted({_top(tr["group"]) for t in reads for tr in t["tracks"] if tr["type"] == "AnimationTrack" and tr["group"]
                         and (any(_lookup(body, c.get("clip"), c.get("clip_id")) for c in tr["clips"])
                              or _lookup(body, tr.get("infinite"), tr.get("infinite_id")))})
        for v in groups or [None]:
            segs, effects, at = [], [], 0.0
            for t in reads:
                for tr in t["tracks"]:
                    g = _top(tr["group"])
                    if g is not None and g != v:
                        continue
                    if tr["type"] == "AnimationTrack":
                        ic = _lookup(body, tr.get("infinite"), tr.get("infinite_id"))
                        if ic:
                            segs.append((at, t["duration"], 0.0, 1.0, ic))
                        segs += [(at + c["start"], c["duration"], c["clip_in"], c["time_scale"] or 1, x)
                                 for c in tr["clips"] if (x := _lookup(body, c.get("clip"), c.get("clip_id")))]
                    effects += [{"t": round(at + c["start"], 3), "d": round(c["duration"], 3), "target": c["target"]}
                                for c in tr["clips"] if c.get("target")]
                at += t["duration"]
            if not segs:
                continue
            frames, layers = _sample(segs, at, body)
            out.append({"name": name if v is None else f"{name} · {v}", "action": name, "slot": detail, "group": slot_group(name),
                        "variant": v, "variants": groups, "timelines": [t["name"] for t in reads], "timeline": True,
                        "frames": frames, "layers": layers, "effects": sorted(effects, key=lambda e: e["t"])})
    return out


def _timeline_fields(t, path=""):
    """[(field path, TimelineAsset PPtr)] anywhere in a view component's typetree, in field order."""
    out = []
    if isinstance(t, dict):
        if set(t) >= {"m_FileID", "m_PathID"}:
            return [(path, t)] if t.get("m_PathID") else []
        for k, v in t.items():
            out += _timeline_fields(v, f"{path}.{k}" if path else k)
    elif isinstance(t, list):
        for i, v in enumerate(t):
            out += _timeline_fields(v, f"{path}[{i}]")
    return out


def view_sets(view, cls):
    """E.G.O view component -> {set name: [TimelineAsset objects]}: "" = _timeline_Intro + _timelineList; named sets =
    fields holding their own timelineIntro + timelineList (_bulletTimelineInfos[i], yinglog_1...). Named sets, when
    present, are the variants (the default list then repeats one of them)."""
    sets = {}
    for path, pp in _timeline_fields(view.read_typetree()):
        o = identities._target(view, pp.get("m_FileID", 0), pp["m_PathID"])
        if o is None or o.type.name != "MonoBehaviour" or cls(o) != "TimelineAsset":
            continue
        head, _, leaf = path.rpartition(".")
        key = head if leaf.lower().startswith("timelineintro") or leaf.lower().startswith("timelinelist") else ""
        intro = "intro" in leaf.lower()
        sets.setdefault(key, []).insert(0, o) if intro else sets.setdefault(key, []).append(o)
    named = {k: v for k, v in sets.items() if k}
    return named or sets


def view_sequences(reached, clips, action):
    """E.G.O skill views: one sequence per timeline set (coins in order). Tracks animate the view's own renderers
    (Character, Character_Effect_n...): the first track with sprites is the body, the others play as layers at the
    character's pivot (shortcut: their own offsets aren't applied yet, refine when a view needs it)."""
    dirs = [o for o in reached.values() if o.type.name == "PlayableDirector"]
    if not dirs or not clips:
        return []
    body = _index(clips)
    view = next((o for o in reached.values() if o.type.name == "MonoBehaviour" and identities._cls(o).startswith("BattleSkillView")
                 and _timeline_fields(o.read_typetree())), None)
    sets = view_sets(view, identities._cls) if view is not None else {}
    if not sets:  # plain views (no timeline fields) play the director's own timeline
        pa = dirs[0].read_typetree().get("m_PlayableAsset") or {}
        o = identities._target(dirs[0], pa.get("m_FileID", 0), pa.get("m_PathID", 0)) if pa.get("m_PathID") else None
        sets = {"": [o]} if o is not None else {}
    out, names = [], sorted(k for k in sets if k)
    for key, tls in sets.items():
        tracks, effects, at = {}, [], 0.0
        for o in tls:
            try:
                t = timeline.read(o, dirs[0], identities._target, identities._cls, identities._path)
            except Exception:
                continue
            for i, tr in enumerate(t["tracks"]):
                if tr["type"] == "AnimationTrack":
                    ic = _lookup(body, tr.get("infinite"), tr.get("infinite_id"))
                    segs = ([(at, t["duration"], 0.0, 1.0, ic)] if ic else []) + [
                        (at + c["start"], c["duration"], c["clip_in"], c["time_scale"] or 1, x)
                        for c in tr["clips"] if (x := _lookup(body, c.get("clip"), c.get("clip_id")))]
                    if segs:
                        tracks.setdefault(tr["bound"] or tr["name"], []).extend(segs)
                effects += [{"t": round(at + c["start"], 3), "d": round(c["duration"], 3), "target": c["target"]}
                            for c in tr["clips"] if c.get("target")]
            at += t["duration"]
        if not tracks:
            continue
        ordered = sorted(tracks.values(), key=lambda segs: -sum(len(sg[4]["frames"]) for sg in segs))
        frames, layers = _sample(ordered[0], at, body)
        for segs in ordered[1:]:  # other renderers of the view, on top
            lf, _ = _sample(segs, at, body)
            if lf:
                layers.append({"front": True, "frames": [dict(f, on=True, dx=0, dy=0, sx=1, sy=1) for f in lf]})
        out.append({"name": f"{action} · {key}" if key else action, "action": action, "group": "skills", "variant": key or None,
                    "variants": names, "timelines": [o.peek_name() for o in tls], "timeline": True,
                    "frames": frames, "layers": layers, "effects": sorted(effects, key=lambda e: e["t"])})
    return out
