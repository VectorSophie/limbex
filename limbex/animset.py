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


def _sample(segs, at, body):
    """Body frames and the used clips' own layers at FPS over [0, at)."""
    frames, last = [], None
    layer_tracks = {}  # (clip, layer index) -> frames
    n = int(at * FPS) + 1
    for step in range(n):
        T = step / FPS
        seg = max((sg for sg in segs if sg[0] <= T < sg[0] + sg[1]), key=lambda sg: sg[0], default=None)
        if seg:
            start, _, clip_in, ts, name = seg
            local = clip_in + (T - start) * ts
            fr = body[name]["frames"]
            last = max((f for f in fr if f["t"] <= local), key=lambda f: f["t"], default=fr[0] if fr else last)
            for i, ly in enumerate(body[name].get("layers") or []):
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


def sequences(reached, body):
    """One playable clip per (action, variant), from motionList slots. body: {clip name: preview clip} (make_anim)."""
    dirs = [o for o in reached.values() if o.type.name == "PlayableDirector"]
    slots = motion_slots(reached)
    if not dirs or not slots or not body:
        return []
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
                         and any(c.get("clip") in body for c in tr["clips"]) | (tr.get("infinite") in body)})
        for v in groups or [None]:
            segs, effects, at = [], [], 0.0
            for t in reads:
                for tr in t["tracks"]:
                    g = _top(tr["group"])
                    if g is not None and g != v:
                        continue
                    if tr["type"] == "AnimationTrack":
                        if tr.get("infinite") in body:
                            segs.append((at, t["duration"], 0.0, 1.0, tr["infinite"]))
                        segs += [(at + c["start"], c["duration"], c["clip_in"], c["time_scale"] or 1, c["clip"])
                                 for c in tr["clips"] if c.get("clip") in body]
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
