"""Animation sets: what an entity can play (actions), the variants each action really has, and one sequence per
(action, variant) sampled for playback and assembled-frame export alike.

Discovery comes from the game's own references: the prefab's CharacterAppearance.motionList (motion slot -> the
timelines it plays, one per coin) and each timeline's GroupTracks (top-level groups = alternatives the game picks
between at run time: Index Yi Sang's normal / Phase2 sets, Ahab's Normal / Upgrade...). Names only label what the
data already shows; curated labels (limbex/curated) annotate, they never decide what exists.
"""
import bisect
import re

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


LAYER = re.compile(r"^(front|back)$|^donotadj|fx|effect|preview|damage|camera|track group", re.I)  # folders: play together
PAIRS = {"normal": "upgrade", "nonebuff": "buff", "off": "on", "false": "true", "before": "after"}  # base -> alternative
TOGGLES = {"iserode", "cartridge", "realisation", "upgrade", "buff", "follower", "unitid"}  # a lone one: on or off


def _stem(g):
    low = g.lower()
    if g.isdigit():
        return "#"
    if low in PAIRS or low in PAIRS.values():
        return PAIRS.get(low, low)
    return low.rsplit("_", 1)[0] if "_" in g else None


def branches(reads):
    """The valid group selections of a sequence -> [{"variant": key or None, "groups": set of top-level groups to play}].
    Folder groups (front/back, FX...) always play. Among the rest, groups of one timeline are alternatives when they
    drive the same object (cameras aside) or share a name family (0/1, promotion_Before/After, UnitID_n, Normal/Upgrade);
    unknown names with siblings are exposed one by one. A lone condition (isErode, cartridge...) is on or off; any other
    lone group plays. Groups in different timelines (coins) are sequential, never alternatives."""
    parent, bound, layers, live, shared = {}, {}, set(), set(), set()

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x
    for t in reads:
        here = {}
        for tr in t["tracks"]:
            g = _top(tr["group"])
            if g is None or not (tr.get("clips") or tr.get("infinite") or tr.get("markers")):
                continue
            if LAYER.search(g):
                layers.add(g)
                continue
            parent.setdefault(g, g)
            here.setdefault(g, set())
            if not tr.get("muted"):
                live.add(g)
            if tr.get("bound") and "camera" not in tr["bound"].lower():
                here[g].add(tr["bound"])
        for g, bs in here.items():
            bound.setdefault(g, set()).update(bs)
        gs = list(here)
        for i, x in enumerate(gs):
            for y in gs[i + 1:]:
                if (_stem(x) or "?") == (_stem(y) or "?") or here[x] & here[y]:
                    if here[x] & here[y]:
                        shared.update((x, y))
                    parent[find(x)] = find(y)
    comps = {}
    for g in parent:
        comps.setdefault(find(g), []).append(g)
    always, choices = set(layers), []
    for c in comps.values():
        c.sort(key=lambda g: (g.lower().rsplit("_", 1)[-1] not in PAIRS, g))  # base first: Normal, Before, off...
        name = _stem(c[0]) or c[0].lower()
        muted = [g for g in c if g not in live]  # authored muted: the game may unmute it, or it may be an unused take
        if len(c) > 1:  # how we know they're alternatives: a shared object, a name family, or not at all (unknown)
            basis = "object" if any(g in shared for g in c) else "family" if _stem(c[0]) else "unknown"
            choices.append((name if _stem(c[0]) else "branch", [(g, {g}) for g in c], basis, muted))
        elif c[0].lower() in TOGGLES or (_stem(c[0]) or "") in TOGGLES:
            choices.append((name, [(c[0], {c[0]}), ("!" + c[0], set())], "condition", muted))
        else:
            always.add(c[0])
    out = [{"variant": None, "groups": set(always), "choice": [], "params": []}]
    for name, ch, basis, muted in choices:
        out = [{"variant": " · ".join(x for x in (o["variant"], k) if x), "groups": o["groups"] | gs, "choice": o["choice"] + [k],
                "params": o["params"] + [{"name": name, "values": [x for x, _ in ch], "basis": basis, "muted": muted}]}
               for o in out for k, gs in ch]
    return out


def _plays(tr, groups):
    g = _top(tr["group"])  # muted tracks still count: the game unmutes the chosen branch in code (Index Yi Sang S3)
    return g is None or bool(LAYER.search(g)) or g in groups or not (tr.get("clips") or tr.get("infinite") or tr.get("markers"))


def follow_profiles(reached):
    """[(slot detail, [TimelineAssets])] from CharacterAppearanceFollowProfile: what the unit plays when it follows
    another unit's skill (additional actors; UnitID_n groups inside pick the lead unit)."""
    out = []
    for o in reached.values():
        if o.type.name == "MonoBehaviour" and identities._cls(o) == "CharacterAppearanceFollowProfile":
            t = o.read_typetree()
            tls = [identities._target(o, r.get("m_FileID", 0), r["m_PathID"]) for r in t.get("timelines") or [] if r.get("m_PathID")]
            if tls and t.get("motion") is not None:
                out.append((t["motion"], [x for x in tls if x is not None]))
    return out


def _top(group):
    return group.split("/", 1)[0] if group else None


def _lookup(body, name, cid):
    return body["by_id"].get(cid) or body["by_name"].get(name)


def _index(clips):
    return {"by_id": {c["id"]: c for c in clips if "id" in c}, "by_name": {c["name"]: c for c in clips}}


def _at(fr, local, cache):
    """The frame max(t <= local) picks (the first of equal times), else None; binary search over the clip's times,
    linear if they aren't sorted. Views sample thousands of steps. cache: {id(frames): (frames, times)} for one call."""
    hit = cache.get(id(fr))
    if hit is None or hit[0] is not fr:
        ts = [f["t"] for f in fr]
        hit = cache[id(fr)] = (fr, ts if all(a <= b for a, b in zip(ts, ts[1:])) else None)
    ts = hit[1]
    if ts is None:
        return max((f for f in fr if f["t"] <= local), key=lambda f: f["t"], default=None)
    i = bisect.bisect_right(ts, local)
    return fr[bisect.bisect_left(ts, ts[i - 1])] if i else None


def _sample(segs, at, body):
    """Body frames and the used clips' own layers at FPS over [0, at). segs: (start, duration, clip_in, scale, clip)."""
    frames, last, cache = [], None, {}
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
            last = _at(fr, local, cache) or (fr[0] if fr else last)
            for i, ly in enumerate(clip.get("layers") or []):
                g = _at(ly["frames"], local, cache)
                layer_tracks.setdefault((name, i), {"front": ly.get("front"), "frames": [None] * n,  # name: part maps
                                                    **({"name": ly["name"]} if ly.get("name") else {})})["frames"][step] = g
        if last:  # between segments the body holds its last pose
            frames.append(dict(last, t=round(T, 4)))
    layers = []
    for lt in layer_tracks.values():
        lf = [dict(g, t=round(s / FPS, 4)) if g else {"t": round(s / FPS, 4), "on": False, "file": None}
              for s, g in enumerate(lt["frames"])]
        layers.append({"front": lt["front"], "frames": lf, **({"name": lt["name"]} if lt.get("name") else {})})
    return frames, layers


def sequences(reached, clips):
    """One playable clip per (action, variant), from motionList slots. clips: make_anim's preview clips."""
    dirs = [o for o in reached.values() if o.type.name == "PlayableDirector"]
    slots = motion_slots(reached)
    if not dirs or not slots or not clips:
        return []
    body = _index(clips)
    out, seen = [], set()
    for detail, tls, follow in [(d, t, False) for d, t in slots] + [(d, t, True) for d, t in follow_profiles(reached)]:
        name = ("Follow " if follow else "") + slot_name(detail)
        if name in seen:  # several appearance components can repeat a slot
            continue
        seen.add(name)
        reads = []
        for o in tls:
            try:
                reads.append(timeline.read(o, dirs[0], identities._target, identities._cls, identities._path))
            except Exception:
                continue
        brs = branches(reads)
        variants = [b["variant"] for b in brs if b["variant"]]
        for br in brs:
            v = br["variant"]
            segs, effects, audio, events, at = [], [], [], [], 0.0
            for t in reads:
                for tr in t["tracks"]:
                    if not _plays(tr, br["groups"]):
                        continue
                    if tr["type"] == "AnimationTrack":
                        ic = _lookup(body, tr.get("infinite"), tr.get("infinite_id"))
                        if ic:
                            segs.append((at, t["duration"], 0.0, 1.0, ic))
                        segs += [(at + c["start"], c["duration"], c["clip_in"], c["time_scale"] or 1, x)
                                 for c in tr["clips"] if (x := _lookup(body, c.get("clip"), c.get("clip_id")))]
                    effects += [{"t": round(at + c["start"], 3), "d": round(c["duration"], 3), "target": c["target"]}
                                for c in tr["clips"] if c.get("target")]
                    audio += [{"t": round(at + c["start"], 3), "d": round(c["duration"], 3), "event": c["event"]}
                              for c in tr["clips"] if c.get("event")]
                    events += [dict(mk, t=round(at + mk["time"], 3)) for mk in tr.get("markers") or []]  # moves, stuns...: listed, not applied
                at += t["duration"]
            if not segs:
                continue
            frames, layers = _sample(segs, at, body)
            out.append({"name": name if v is None else f"{name} · {v}", "action": name, "slot": detail, "group": "extra" if follow else slot_group(name),
                        "variant": v, "variants": variants, "choice": br["choice"], "params": br["params"],
                        "timelines": [t["name"] for t in reads], "timeline": True,
                        "frames": frames, "layers": layers, "effects": sorted(effects, key=lambda e: e["t"]),
                        "audio": sorted(audio, key=lambda e: e["t"]), "events": sorted(events, key=lambda e: e["t"])})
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


def _active(segs, T):
    seg = max((sg for sg in segs if sg[0] <= T < sg[0] + sg[1]), key=lambda sg: sg[0], default=None)
    return (seg[4], seg[2] + (T - seg[0]) * seg[3]) if seg else (None, None)


def view_sequences(reached, clips, action, placer=None):
    """E.G.O skill views: one sequence per timeline set (coins in order). Tracks animate the view's own renderers
    (Character, Character_Effect_n...): the track with the most sprite frames is the body, the others play as layers
    placed where their renderers are relative to the body's (placer: see preview.view_placer)."""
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
    out, names, built = [], sorted(k for k in sets if k), []
    for key, tls in sets.items():
        reads = []
        for o in tls:
            try:
                reads.append(timeline.read(o, dirs[0], identities._target, identities._cls, identities._path))
            except Exception:
                continue
        built += [(key, tls, reads, br) for br in branches(reads)]
    allv = [" · ".join(x for x in (k, br["variant"]) if x) for k, _, _, br in built]
    for key, tls, reads, br in built:
        tracks, effects, audio, events, at = {}, [], [], [], 0.0
        for t in reads:
            for i, tr in enumerate(t["tracks"]):
                if not _plays(tr, br["groups"]):
                    continue
                if tr["type"] == "AnimationTrack":
                    ic = _lookup(body, tr.get("infinite"), tr.get("infinite_id"))
                    segs = ([(at, t["duration"], 0.0, 1.0, ic)] if ic else []) + [
                        (at + c["start"], c["duration"], c["clip_in"], c["time_scale"] or 1, x)
                        for c in tr["clips"] if (x := _lookup(body, c.get("clip"), c.get("clip_id")))]
                    if segs:
                        tracks.setdefault(tr["bound"] or tr["name"], {"segs": [], "bid": tr.get("bound_id"), "path": tr["bound"] or tr["name"]})["segs"].extend(segs)
                effects += [{"t": round(at + c["start"], 3), "d": round(c["duration"], 3), "target": c["target"]}
                            for c in tr["clips"] if c.get("target")]
                audio += [{"t": round(at + c["start"], 3), "d": round(c["duration"], 3), "event": c["event"]}
                          for c in tr["clips"] if c.get("event")]
                events += [dict(mk, t=round(at + mk["time"], 3)) for mk in tr.get("markers") or []]  # moves, stuns...: listed, not applied
            at += t["duration"]
        if not tracks:
            continue
        ordered = sorted(tracks.values(), key=lambda tk: -sum(len(sg[4]["frames"]) for sg in tk["segs"]))
        bt = ordered[0]
        frames, layers = _sample(bt["segs"], at, body)

        def where(tk, T):
            c, local = _active(tk["segs"], T)
            return placer(tk["bid"], c["id"], local) if c and placer and tk["bid"] is not None and "id" in c else None
        for tk in ordered[1:]:  # other renderers of the view, on top, at their own place relative to the body
            lf, _ = _sample(tk["segs"], at, body)
            out_f, front = [], None
            for f in lf:
                p, q = where(tk, f["t"]), where(bt, f["t"])
                c, _ = _active(bt["segs"], f["t"])
                ppu = (c or {}).get("ppu", 100)
                if p and q:
                    (lx, ly), (lsx, lsy), lo = p
                    (bx, by), (bsx, bsy), bo = q
                    front = lo > bo if front is None else front
                    out_f.append(dict(f, on=True, dx=round((lx - bx) / (bsx or 1) * ppu, 1), dy=round((ly - by) / (bsy or 1) * ppu, 1),
                                      sx=round(lsx / (bsx or 1), 3), sy=round(lsy / (bsy or 1), 3)))
                else:  # unplaceable (no binding): at the character's pivot, flagged
                    out_f.append(dict(f, on=True, dx=0, dy=0, sx=1, sy=1, unplaced=True))
            if out_f:
                low = tk["path"].lower()
                role = "map" if "skillmaps" in low else "camera" if "skillcameras" in low else "unit"
                layers.append({"front": bool(front) if role != "map" else False, "frames": out_f, "renderer": tk["path"], "role": role})
        v = " · ".join(x for x in (key, br["variant"]) if x) or None
        sp = [{"name": "set", "values": names}] if key else []
        out.append({"name": f"{action} · {v}" if v else action, "action": action, "group": "skills", "variant": v,
                    "variants": [x for x in allv if x], "choice": ([key] if key else []) + br["choice"], "params": sp + br["params"],
                    "timelines": [o.peek_name() for o in tls], "timeline": True,
                    "frames": frames, "layers": layers, "effects": sorted(effects, key=lambda e: e["t"]),
                        "audio": sorted(audio, key=lambda e: e["t"]), "events": sorted(events, key=lambda e: e["t"])})
    return out
