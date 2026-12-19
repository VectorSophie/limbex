"""Frame-object motions: the third way the game animates a character, beside sprite-swap AnimationClips and Spine.

Used by many Abnormalities and some bosses (docs/animation-pipeline.md#frame-object-motions). The appearance's motion
component (the MonoBehaviour with `motionList`, `isSpineAnim` 0) points each motion slot at a GameObject under
`.../[SpRenderer]/Motion/`: `idle`, `move`, `dmg`, `gud`, `skill1`... A motion object holds one GameObject per frame
(`skill1_f1`..`f5`), and each frame holds one SpriteRenderer per layer with its own sprite, local position and sorting
order, named `<motion>_f<frame>_l<layer>[_p<part>]_<n|d|nd>` (intact, destroyed, both) or `_e...` (an effect layer).

Timing comes from ordinary AnimationClips: the root Animator's (Default, Move, Damaged...) and the skills' Timeline
clips, which key `m_IsActive` on the frame objects (and `m_Enabled` on single renderers). The prefab's own active
flags are the resting pose. So a clip becomes a standard preview clip: every motion renderer is a placed layer, on
when its chain is active; the body is empty. preview.place() already composes these curves; nothing here guesses a
timing or a position the data doesn't give.

Part states come only from the prefab's partsViewInfo (part id -> normal / destroyed renderers): Intact hides every
listed destroyed renderer; '<part> destroyed' swaps that part's normal renderers for its destroyed ones. Renderers no
part lists are drawn as the prefab has them.
"""
import zlib

FPS = 30


def motion_component(reached):
    """The appearance's motion component typetree if it animates by frame objects (motionList with motionObjects and
    no Spine), else None."""
    for o in reached.values():
        if o.type.name != "MonoBehaviour":
            continue
        try:
            t = o.read_typetree()
        except Exception:
            continue
        ml = t.get("motionList")
        if ml and not all(m.get("isSpineAnim") for m in ml):  # slots may name no objects (Golden Apple): see derive_roots
            return t
    return None


def _path_hashes(go):
    """crc32 of a GameObject's transform path from each of its ancestors: bindings are relative to whichever Animator
    plays them, which may sit below the prefab root (Nothing There)."""
    names = []
    tr = next(c.component.read() for c in go.m_Component if c.component.type.name == "Transform")
    while True:
        father = tr.m_Father
        names.append(tr.m_GameObject.read().m_Name)
        if not father.m_PathID:
            break
        tr = father.read()
    names = list(reversed(names))[1:]  # below the prefab root
    return {zlib.crc32("/".join(names[i:]).encode()) for i in range(len(names))}


def motion_roots(comp, root):
    """{slot detail: path hashes of the motion objects that slot names}."""
    out = {}
    for m in comp.get("motionList") or []:
        for p in m.get("motionObjects") or []:
            o = root.assets_file.objects.get(p.get("m_PathID")) if not p.get("m_FileID") else None
            if o is not None:
                try:
                    out.setdefault(m.get("_motiondetail"), set()).update(_path_hashes(o.read()))
                except Exception:
                    pass
    return out


def derive_roots(o_clips, tree, floats_of, active):
    """{None: motion objects} for prefabs whose slots name none: the parents of the objects the clips switch on and
    off (m_IsActive keys), where those hold sprite renderers."""
    keyed = set()
    for o in o_clips:
        try:
            keyed |= {k[0] for k in floats_of(o.read_typetree()) if k[1] == 1 and k[2] == active}
        except Exception:
            pass
    drawn = {n["hash"] for chain, sr, _ in tree.values() if sr is not None for n in chain}
    roots = {tree[h][0][1]["hash"] for h in keyed if h in tree and h in drawn and len(tree[h][0]) > 1}
    # no frame objects at all: a prop whose clips only move its renderers; all of it is one resting motion
    return {None: roots or {chain[-1]["hash"] for chain, sr, _ in tree.values() if sr is not None}}


def timeline_slots(reached):
    """{AnimationClip name: slot detail} for the clips the motion slots' Timelines play (their Animation Tracks)."""
    from . import animset, identities
    out = {}
    for detail, tls in animset.motion_slots(reached):
        for tl in tls:
            try:
                for trp in tl.read_typetree().get("m_Tracks") or []:
                    tr = identities._target(tl, trp.get("m_FileID", 0), trp.get("m_PathID", 0))
                    for cl in (tr.read_typetree().get("m_Clips") or []) if tr is not None else []:
                        a = identities._target(tr, cl["m_Asset"].get("m_FileID", 0), cl["m_Asset"].get("m_PathID", 0))
                        ref = (a.read_typetree() if a is not None else {}).get("m_Clip")
                        clip = identities._target(a, ref.get("m_FileID", 0), ref.get("m_PathID", 0)) if ref and ref.get("m_PathID") else None
                        if clip is not None and clip.type.name == "AnimationClip":
                            out.setdefault(clip.peek_name(), detail)
            except Exception:
                continue
    return out


def name_actions(clips, timeline):
    """Actions for root-Animator clips, by the slot their name says (_Default, _Move, _Damaged...). Clips a slot's
    Timeline plays stay raw: AnimationSet builds those actions from the Timeline (coin chains, effects), as for
    identities. Timeline recordings ('Recorded') stay raw too."""
    from .animset import slot_group, slot_name
    names = {0: "Default", 4: "Damaged"}
    out = []
    for c in clips:
        d = None if c["name"] in timeline else slot_of(c["name"])
        if d is None or c["name"].startswith("Recorded"):
            out.append(c)
            continue
        a = names.get(d) or slot_name(d)
        out.append(dict(c, action=a, group="idle/move" if a == "Default" else "reactions" if a == "Damaged" else slot_group(a)))
    return out


def slot_of(clip_name):
    """The motion slot a root-Animator clip is named for (<prefab>_Default -> 0, _Damaged -> 4, _Move -> 5, S1 -> 7...)."""
    from .animset import SLOTS
    names = {v: k for k, v in SLOTS.items()} | {"Default": 0, "Damaged": 4, "Damage": 4}
    return names.get(clip_name.rsplit("_", 1)[-1])


def clips(o_clips, tree, slots, sprite_file, place, floats_of, enabled, controller):
    """Standard preview clips for the frame-object motions: for every AnimationClip that keys the motion objects or
    plays on the root Animator (controller: its clip names), every motion renderer placed and switched per frame.
    slots: motion_roots()."""
    roots = set().union(*slots.values()) if slots else set()
    layers = [(h, chain, sr, i) for h, (chain, sr, i) in tree.items() if sr is not None and any(n["hash"] in roots for n in chain)]
    if not layers:
        return []
    owner = {h: next(n["hash"] for n in reversed(chain) if n["hash"] in roots) for h, chain, _, _ in layers}  # outermost motion object
    subtree = {}
    for h, chain, _, _ in layers:
        r = owner[h]
        for n in chain:
            subtree.setdefault(r, set()).add(n["hash"])
            if n["hash"] == r:
                break
    resting = {r for r in subtree if all(n["active"] for h, chain, _, _ in layers if owner[h] == r for n in chain if n["hash"] == r)}
    under = set().union(*subtree.values())
    sprites = {}
    for h, chain, sr, i in layers:
        try:
            sprites[h] = sprite_file(sr.m_Sprite.deref()) if sr.m_Sprite.m_PathID else None
        except Exception:
            sprites[h] = None
    ppu = next((s["ppu"] for s in sprites.values() if s), 100)
    out = []
    for o in o_clips:
        name = o.peek_name()
        try:
            tt = o.read_typetree()
            floats = floats_of(tt)
        except Exception:
            continue
        if name not in controller and not any(k[0] in under for k in floats):
            continue
        keyed = {k[0] for k in floats}
        # the motion component shows only the motion being played, switched on: the objects this clip keys inside of,
        # else its slot's (by name), else the resting ones. A curve on the motion object itself still rules it.
        playing = {r for r, hs in subtree.items() if hs & keyed} or (slots.get(slot_of(name), set()) & set(subtree)) or resting
        switched = playing - keyed
        end = float(tt.get("m_MuscleClip", {}).get("m_StopTime") or 0.0)
        steps = max(1, int(round(end * FPS)) + 1)
        lays = []
        for h, chain, sr, i in layers:
            im = sprites.get(h)
            if not im or owner[h] not in playing:
                continue
            en = floats.get((h, 212, enabled))
            lf, any_on = [], False
            for step in range(steps):
                t = step / FPS
                ch = [dict(n, active=True) if n["hash"] in switched else n for n in chain] if switched else chain
                (lx, ly), (lsx, lsy), on = place(ch, t, floats)
                on = on and (en[0](t) > 0.5 if en and en[0] else bool(sr.m_Enabled))
                any_on |= on
                k = ppu / (im.get("ppu") or ppu)  # a sprite authored at another pixels-per-unit draws at its world size
                lf.append(dict({k2: v for k2, v in im.items() if k2 != "ppu"}, t=round(t, 4), on=on, dx=round(lx * ppu, 1),
                               dy=round(ly * ppu, 1), sx=round(lsx * k, 3), sy=round(lsy * k, 3)))
            if any_on:
                lays.append(((sr.m_SortingOrder, i), {"front": True, "frames": lf, "name": chain[0]["name"]}))
        if lays:
            blank = {"file": None, "px": 0, "py": 0, "w": 0, "h": 0}
            out.append({"name": name, "id": o.path_id, "ppu": ppu, "motion": "frame_objects",
                        "frames": [dict(blank, t=0.0)] + ([dict(blank, t=round(end, 4))] if end > 0 else []),
                        "layers": [ly for _, ly in sorted(lays, key=lambda x: x[0])]})
    return out


def with_states(clips, parts):
    """Part states as a 'state' parameter (Intact, '<part id> destroyed' per part with destroyed renderers, All
    destroyed), from partsViewInfo; clips without listed destroyed renderers are returned unchanged."""
    normal = {n: p["id"] for p in parts for n in p.get("normal", [])}
    destroy = {n: p["id"] for p in parts for n in p.get("destroy", [])}
    out = []
    for c in clips:
        if not c.get("layers"):
            out.append(c)
            continue
        tagged = [dict(ly, **({"part": destroy[ly.get("name")], "state": "destroy"} if ly.get("name") in destroy else
                               {"part": normal[ly.get("name")], "state": "normal"} if ly.get("name") in normal else {}))
                  for ly in c.get("layers") or []]
        broken = sorted({ly["part"] for ly in tagged if ly.get("state") == "destroy"})
        if not broken:
            out.append(dict(c, layers=tagged))
            continue
        states = [("Intact", set())] + [(f"{p} destroyed", {p}) for p in broken] + ([("All destroyed", set(broken))] if len(broken) > 1 else [])
        values = [s for s, _ in states]
        for label, gone in states:
            keep = [ly for ly in tagged if not (ly.get("state") == "destroy" and ly["part"] not in gone)
                    and not (ly.get("state") == "normal" and ly["part"] in gone)]
            out.append(dict(c, layers=keep, choice=[label, *c.get("choice", [])],
                            params=[{"name": "state", "values": values}, *c.get("params", [])],
                            variant=" · ".join(x for x in (label, c.get("variant")) if x)))
    return out
