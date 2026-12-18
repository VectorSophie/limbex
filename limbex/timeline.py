"""Unity Timeline -> plain data: what a skill plays, when, and on which of her objects.

Limbus skills are TimelineAssets played by the identity prefab's PlayableDirector: animation tracks (body clips),
EffectActivateTimelineTrack (effect objects switched on by exposed reference), FMOD tracks (sounds, voice),
camera and movement tracks, markers (hits, camera shakes). Field layout: com.unity.timeline (TimelineAsset.cs,
TrackAsset.cs, TimelineClip.cs); exposed references resolve by PropertyName id against the director's table.
"""
from .rigs import _pp


def _scalars(t):
    """A typetree's own plain fields (no m_ bookkeeping, no object references)."""
    return {k: v for k, v in t.items() if not k.startswith("m_") and isinstance(v, (int, float, str, bool))}


def read(tl, director, target, cls, path):
    """tl: a TimelineAsset object; director: the PlayableDirector that plays it. target(o, file_id, path_id) resolves a
    PPtr; cls(o) -> script class name; path(o) -> transform path of the object it sits on (prefab root = "").
    -> {"name", "duration", "tracks": [{"type", "name", "group", "muted", "bound", "clips", "markers"}]}."""
    d = director.read_typetree()
    bound, bound_id = {}, {}
    for b in d.get("m_SceneBindings") or []:
        k, v = target(director, *_pp(b["key"])), target(director, *_pp(b["value"]))
        if k is not None and v is not None:
            bound[k.path_id], bound_id[k.path_id] = path(v), v.path_id
    exposed = {}
    for name, v in (d.get("m_ExposedReferences") or {}).get("m_References") or []:
        o = target(director, *_pp(v))
        if o is not None:
            exposed[int(name)] = path(o)  # player builds store the PropertyName id; compare as ints
    tracks = []

    def walk(ref, group):
        o = target(tl, *_pp(ref))
        if o is None:
            return
        t = o.read_typetree()
        if cls(o) == "GroupTrack":
            for ch in t.get("m_Children") or []:
                walk(ch, f"{group}/{t.get('m_Name')}" if group else t.get("m_Name"))
            return
        clips = []
        for c in t.get("m_Clips") or []:
            a = target(o, *_pp(c["m_Asset"]))
            at = a.read_typetree() if a is not None else {}
            r = {"start": c["m_Start"], "duration": c["m_Duration"], "clip_in": c.get("m_ClipIn", 0.0),
                 "time_scale": c.get("m_TimeScale", 1.0), "type": cls(a) if a is not None else None, "name": c.get("m_DisplayName", "")}
            if "m_Clip" in at:
                ac = target(a, *_pp(at["m_Clip"]))
                r["clip"] = ac.read_typetree().get("m_Name") if ac is not None else None
                if ac is not None:
                    r["clip_id"] = ac.path_id  # names repeat ("Recorded" in every E.G.O view): the id identifies
            if isinstance(at.get("exposedReference"), dict):
                r["target"] = exposed.get(int(at["exposedReference"].get("exposedName") or 0))
            if "eventName" in at:
                r["event"] = at["eventName"]
            if isinstance(at.get("moveInfo"), dict):
                r["move"] = _scalars(at["moveInfo"])
            clips.append(r)
        markers = []
        for m in (t.get("m_Markers") or {}).get("m_Objects") or []:
            mo = target(o, *_pp(m))
            if mo is not None:
                mt = mo.read_typetree()
                markers.append(dict({"time": mt.get("m_Time", 0.0), "type": cls(mo)}, **_scalars(mt)))
        tr = {"type": cls(o), "name": t.get("m_Name"), "group": group, "muted": bool(t.get("m_Muted")),
              "bound": bound.get(o.path_id), "bound_id": bound_id.get(o.path_id), "clips": sorted(clips, key=lambda c: c["start"]),
              "markers": sorted(markers, key=lambda m: m["time"])}
        if _pp(t.get("m_InfiniteClip"))[1]:  # a recorded clip playing for the whole timeline (E.G.O bodies)
            ic = target(o, *_pp(t["m_InfiniteClip"]))
            if ic is not None:
                tr["infinite"], tr["infinite_id"] = ic.read_typetree().get("m_Name"), ic.path_id
        tracks.append(tr)

    tt = tl.read_typetree()
    for ref in tt.get("m_Tracks") or []:
        walk(ref, None)
    top = []  # the timeline's own marker track: jumps, voice, target markers
    mt = target(tl, *_pp(tt.get("m_MarkerTrack"))) if _pp(tt.get("m_MarkerTrack"))[1] else None
    for m in ((mt.read_typetree().get("m_Markers") or {}).get("m_Objects") or []) if mt is not None else []:
        mo = target(mt, *_pp(m))
        if mo is not None:
            mtt = mo.read_typetree()
            top.append(dict({"time": mtt.get("m_Time", 0.0), "type": cls(mo)}, **_scalars(mtt)))
    ends = [c["start"] + c["duration"] for tr in tracks for c in tr["clips"]] + [m["time"] for tr in tracks for m in tr["markers"]]
    ends += [m["time"] for m in top]
    return {"name": tt.get("m_Name"), "duration": max(ends, default=0.0), "tracks": tracks,
            "markers": sorted(top, key=lambda m: m["time"])}
