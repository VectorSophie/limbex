"""Layered Spine rigs: the game sometimes draws one character with several skeletons stacked under one parent
(Pequod Ishmael's back hair is its own skeleton behind the body). Runtimes that play one skeleton per character
(Slay the Spire 2, most Godot setups) then lose the other layers. find() reads the layers from the prefab;
combine() folds them into one skeleton + atlas that draws the same thing."""
import copy
import json
import os
import re
from dataclasses import dataclass, field

TIMELINE_GROUPS = ("ik", "transform", "path")


class Unsupported(Exception):
    """These layers can't be folded into one skeleton exactly; the rig description still lists them."""


@dataclass
class Layer:
    name: str        # skeleton file stem, used to rename what collides
    data: dict       # Spine JSON
    atlas: str = ""  # .atlas text
    sources: list = field(default_factory=list)  # [{bundle, path_id}] of the JSON and atlas TextAssets
    place: tuple = None  # (x, y, scaleX, scaleY) in the combined skeleton's units, if the game draws it elsewhere


def _skins(d):
    s = d.get("skins") or []
    return s if isinstance(s, list) else [{"name": k, "attachments": v} for k, v in s.items()]


def _weighted(att):
    v = att.get("vertices")
    if v is None:
        return False
    n = len(att["uvs"]) if "uvs" in att else 2 * att.get("vertexCount", len(v) // 2)
    return len(v) != n


def _remap_weighted(v, index):
    out, i = list(v), 0
    while i < len(out):
        n = int(out[i]); i += 1
        for _ in range(n):
            out[i] = index[int(out[i])]; i += 4
    return out


def _atlas_pages(text):
    """-> [(page name, page text, [region names])]; pages are separated by blank lines."""
    pages = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        if not lines or not lines[0].strip():
            continue
        regions = [l.strip() for l in lines[1:] if l.strip() and ":" not in l]
        pages.append((lines[0].strip(), block, regions))
    return pages


def _timelines(d, kind, name):
    """{animation: timeline} for one bone / constraint, so shared parts are only shared if they also move alike."""
    key = "bones" if kind == "bone" else kind
    return {an: a[key][name] for an, a in (d.get("animations") or {}).items() if name in (a.get(key) or {})}


def placements(infos, base):
    """Each layer's static placement relative to infos[base] (rig layer dicts), in that layer's skeleton units:
    [(x, y, scaleX, scaleY) or None]. Unity draws a vertex v at position + scale * data_scale * v."""
    for k in ("rotation", "anchored", "flip", "component"):
        if len({json.dumps(i.get(k)) for i in infos}) > 1:
            raise Unsupported(f"the layers differ in {k}")
    names = [os.path.basename(i["skeleton"]) for i in infos]
    if len(set(names)) < len(names):
        raise Unsupported("copies of one skeleton placed separately (a group of props, not one character)")
    B = infos[base]
    bx, by = B["scale"][0] * B["data_scale"], B["scale"][1] * B["data_scale"]
    out = []
    for i in infos:
        p = ((i["position"][0] - B["position"][0]) / bx, (i["position"][1] - B["position"][1]) / by,
             i["scale"][0] * i["data_scale"] / bx, i["scale"][1] * i["data_scale"] / by)
        out.append(None if all(abs(a - b) < 1e-6 for a, b in zip(p, (0, 0, 1, 1))) else p)
    return out


def combine(layers):
    """Layers back to front -> (Spine JSON, atlas text) drawing all of them in one skeleton. Parts that are identical
    (same setup, same timelines) are kept once; anything that would collide gets "@<layer>"."""
    vers = {".".join(str(l.data.get("skeleton", {}).get("spine", "")).split(".")[:2]) for l in layers}
    if len(vers) != 1:
        raise Unsupported(f"different Spine versions: {sorted(vers)}")
    base = max(layers, key=lambda l: len(l.data.get("slots") or []))
    head = {k: v for k, v in base.data.get("skeleton", {}).items() if k in ("spine", "x", "y", "width", "height", "fps")}
    out = {"skeleton": head, "bones": [], "slots": [], "ik": [], "transform": [], "path": [], "skins": [], "events": {},
           "animations": {}}
    bone_of, bone_tl, cons_of, cons_tl = {}, {}, {}, {}  # merged name -> definition / timelines (for sharing checks)
    maps = []
    placed = any(L.place for L in layers)
    if placed:  # placed layers hang under their own placement bone; everything under one new, static root
        out["bones"].append({"name": "limbex_root"})
        bone_of["limbex_root"], bone_tl["limbex_root"] = {"name": "limbex_root"}, []
    for li, L in enumerate(layers):
        d = L.data
        bmap, smap, cmap, emap = {}, {}, {}, {}
        top = "limbex_root"
        if L.place:
            x, y, sx, sy = L.place
            if (sx, sy) != (1, 1):
                for b in d.get("bones") or []:
                    if b.get("transform", "normal") != "normal":  # it would ignore the placement's scale
                        raise Unsupported(f"{L.name}: bone {b['name']} uses {b['transform']}, so it can't be scaled into place")
            top = f"place@{L.name}"
            pb = {"name": top, "parent": "limbex_root", "x": x, "y": y, "scaleX": sx, "scaleY": sy}
            out["bones"].append(pb)
            bone_of[top], bone_tl[top] = pb, []
        for b in d.get("bones") or []:
            nb = dict(b)
            if "parent" in b:
                nb["parent"] = bmap[b["parent"]]
            elif placed:
                nb["parent"] = top
            tl = _timelines(d, "bone", b["name"])
            name = b["name"]
            if L.place:
                name = f"{name}@{L.name}"  # never shared: the same-named bone elsewhere sits somewhere else
            elif name in bone_of:
                same = {**bone_of[name], "name": None} == {**nb, "name": None} and bone_tl[name] == tl
                if same:
                    bmap[b["name"]] = name
                    continue
                name = f"{b['name']}@{L.name}"
                if "parent" not in b:  # a second root: hang it under the shared root only if that root never moves
                    r = out["bones"][0]
                    if set(r) - {"name"} or bone_tl[r["name"]]:
                        raise Unsupported(f"{L.name}: its root bone differs from the other layers'")
                    nb["parent"] = r["name"]
            nb["name"] = name
            bmap[b["name"]] = name
            bone_of[name], bone_tl[name] = nb, tl
            out["bones"].append(nb)
        for s in d.get("slots") or []:
            name = s["name"] if s["name"] not in {x["name"] for x in out["slots"]} else f"{s['name']}@{L.name}"
            smap[s["name"]] = name
            out["slots"].append({**s, "name": name, "bone": bmap[s["bone"]]})
        for kind in TIMELINE_GROUPS:
            order_base = 1 + max((c.get("order", 0) for k in TIMELINE_GROUPS for c in out[k]), default=-1)
            for c in d.get(kind) or []:
                nc = {**c, "bones": [bmap[x] for x in c.get("bones", [])]}
                if "target" in c:
                    nc["target"] = smap[c["target"]] if kind == "path" else bmap[c["target"]]
                tl, name = _timelines(d, kind, c["name"]), c["name"]
                if (kind, name) in cons_of:
                    if {**cons_of[kind, name], "order": 0} == {**nc, "order": 0} and cons_tl[kind, name] == tl:
                        cmap[kind, c["name"]] = name
                        continue
                    name = f"{name}@{L.name}"
                nc["name"], nc["order"] = name, c.get("order", 0) + (order_base if li else 0)
                cmap[kind, c["name"]] = name
                cons_of[kind, name], cons_tl[kind, name] = nc, tl
                out[kind].append(nc)
        for en, ev in (d.get("events") or {}).items():
            name = en if out["events"].get(en, ev) == ev else f"{en}@{L.name}"
            emap[en] = name
            out["events"][name] = ev
        maps.append((bmap, smap, cmap, emap))

    # atlas: identical pages once; a region name already used by another page gets "<layer>/" and attachments a path
    pages, regions, rmaps = {}, set(), []
    for L in layers:
        rmap = {}
        for page, text, regs in _atlas_pages(L.atlas):
            if page in pages:
                if pages[page] != text:
                    raise Unsupported(f"two different atlas pages are both called {page}")
                continue
            for r in regs:
                if r in regions:
                    rmap[r] = f"{L.name}/{r}"
                    text = re.sub(rf"(?m)^{re.escape(r)}$", rmap[r], text)
            regions.update(rmap.get(r, r) for r in regs)
            pages[page] = text
        rmaps.append(rmap)

    index = {b["name"]: i for i, b in enumerate(out["bones"])}
    skins = {}
    for L, (bmap, smap, cmap, emap), rmap in zip(layers, maps, rmaps):
        bidx = [index[bmap[b["name"]]] for b in L.data.get("bones") or []]
        for sk in _skins(L.data):
            m = skins.setdefault(sk["name"], {"name": sk["name"], "attachments": {}})
            for k in ("bones",) + TIMELINE_GROUPS:
                if sk.get(k):
                    m.setdefault(k, [])
                    m[k] += [x for x in ((bmap[y] if k == "bones" else cmap[k, y]) for y in sk[k]) if x not in m[k]]
            for slot, atts in (sk.get("attachments") or {}).items():
                dst = m["attachments"].setdefault(smap[slot], {})
                for an, att in atts.items():
                    a = copy.deepcopy(att)
                    region = a.get("path", an)
                    if a.get("type", "region") in ("region", "mesh", "linkedmesh") and region in rmap:
                        a["path"] = rmap[region]
                    if _weighted(a):
                        a["vertices"] = _remap_weighted(a["vertices"], bidx)
                    if "end" in a:
                        a["end"] = smap[a["end"]]
                    dst[an] = a
    out["skins"] = sorted(skins.values(), key=lambda s: s["name"] != "default")

    names = []
    for L in layers:
        names += [a for a in (L.data.get("animations") or {}) if a not in names]
    for an in names:
        A = out["animations"][an] = {}
        orders = []  # per layer: [(time, offsets)] with merged slot names
        for L, (bmap, smap, cmap, emap) in zip(layers, maps):
            a = (L.data.get("animations") or {}).get(an)
            if a is None:
                continue
            for b, t in (a.get("bones") or {}).items():
                A.setdefault("bones", {}).setdefault(bmap[b], t)
            for s, t in (a.get("slots") or {}).items():
                A.setdefault("slots", {})[smap[s]] = t
            for kind in TIMELINE_GROUPS:
                for c, t in (a.get(kind) or {}).items():
                    A.setdefault(kind, {}).setdefault(cmap[kind, c], t)
            for skin, slots in (a.get("deform") or {}).items():
                for s, t in slots.items():
                    A.setdefault("deform", {}).setdefault(skin, {})[smap[s]] = t
            for ev in a.get("events") or []:
                A.setdefault("events", []).append({**ev, "name": emap[ev["name"]]})
            if a.get("drawOrder"):
                orders.append([(k.get("time", 0), [{**o, "slot": smap[o["slot"]]} for o in k.get("offsets") or []])
                               for k in a["drawOrder"]])
        if "events" in A:
            A["events"].sort(key=lambda e: e.get("time", 0))
        if orders:  # a key sets the whole order: each key must carry the other layers' orders still in force
            keys = []
            for t in sorted({t for o in orders for t, _ in o}):
                offs = []
                for o in orders:
                    now = [x for x in o if x[0] <= t]
                    offs += now[-1][1] if now else []
                keys.append({"time": t, "offsets": offs})
            A["drawOrder"] = keys
    for k in ("ik", "transform", "path"):
        if not out[k]:
            del out[k]
    if not out["events"]:
        del out["events"]
    return out, "\n\n".join(pages.values()) + "\n"


def dumps(d):
    return json.dumps(d, ensure_ascii=False, indent=1)


def _pp(x):
    return (x.get("m_FileID", 0), x.get("m_PathID", 0)) if isinstance(x, dict) else (0, 0)


def dedupe(found):
    """The same layers in several prefabs (cut-in and appearance) are one rig; the others go in also_in."""
    out = {}
    for r in found:
        k = tuple((l["skeleton"], l["active"]) for l in r["layers"])
        if k in out:
            out[k].setdefault("also_in", []).append(r["prefab"])
        else:
            out[k] = r
    return list(out.values())


def find(objects, saved, target, key):
    """Spine renderers that share a parent, for every prefab in `objects` whose skeleton data was exported.
    saved: object key -> exported file path. target(o, file_id, path_id) resolves a PPtr; key(o) -> object key.
    -> [{"name", "prefab", "parent", "same_space", "layers": [...]}], layers back to front."""
    import collections
    groups = collections.defaultdict(list)
    for o in objects:
        if o.type.name != "MonoBehaviour":
            continue
        try:
            t = o.read_typetree()
        except Exception:
            continue
        if "skeletonDataAsset" not in t or not _pp(t["skeletonDataAsset"])[1]:
            continue
        try:
            sda = target(o, *_pp(t["skeletonDataAsset"]))
            sd = sda.read_typetree()
            js = target(sda, *_pp(sd.get("skeletonJSON")))
            atl = []
            for a in sd.get("atlasAssets") or []:
                aa = target(sda, *_pp(a))
                atl.append(target(aa, *_pp(aa.read_typetree().get("atlasFile"))) if aa is not None else None)
            go = target(o, *_pp(t["m_GameObject"]))
            gt = go.read_typetree()
            comps = [target(go, *_pp(c.get("component", c))) for c in gt.get("m_Component", [])]
            tr = next(c for c in comps if c is not None and c.type.name in ("Transform", "RectTransform"))
            tt = tr.read_typetree()
            father = target(tr, *_pp(tt["m_Father"])) if _pp(tt["m_Father"])[1] else None
            sibling = [_pp(c)[1] for c in father.read_typetree()["m_Children"]].index(tr.path_id) if father is not None else 0
            rend = next((c.read_typetree() for c in comps if c is not None and c.type.name == "MeshRenderer"), {})
            names, p = [gt["m_Name"]], father
            while p is not None:
                pt = p.read_typetree()
                names.append(target(p, *_pp(pt["m_GameObject"])).read_typetree()["m_Name"])
                p = target(p, *_pp(pt["m_Father"])) if _pp(pt["m_Father"])[1] else None
        except Exception:
            continue
        if js is None or key(js) not in saved or any(a is None or key(a) not in saved for a in atl):
            continue  # its data wasn't exported with this unit
        graphic = "startingAnimation" in t
        r3 = lambda v: [round(v[k], 4) for k in ("x", "y", "z", "w") if k in v]  # noqa: E731
        groups[(names[-1], tuple(reversed(names[1:])))].append({
            "skeleton": saved[key(js)], "atlas": [saved[key(a)] for a in atl], "game_object": gt["m_Name"],
            "component": "SkeletonGraphic" if graphic else "SkeletonAnimation", "active": bool(gt.get("m_IsActive", 1)),
            "enabled": bool(t.get("m_Enabled", 1)) and bool(rend.get("m_Enabled", 1)),  # drawn, not just present
            "skin": t.get("initialSkinName") or "default",
            "animation": t.get("startingAnimation" if graphic else "_animationName") or None,
            "loop": bool(t.get("startingLoop" if graphic else "loop", 0)), "time_scale": t.get("timeScale", 1),
            "position": r3(tt["m_LocalPosition"]), "anchored": r3(tt.get("m_AnchoredPosition", {})),
            "rotation": r3(tt["m_LocalRotation"]), "scale": r3(tt["m_LocalScale"]), "data_scale": sd.get("scale"),
            "flip": [t.get("initialFlipX", 0), t.get("initialFlipY", 0)],
            "sorting": [rend.get("m_SortingLayerID", 0), rend.get("m_SortingOrder", 0)], "sibling": sibling,
            "sources": [{"path_id": x.path_id, "name": x.peek_name()} for x in [js, *atl]]})
    out = []
    for (prefab, parent), ls in groups.items():
        if len(ls) < 2:
            continue
        # UI (SkeletonGraphic) draws in hierarchy order; mesh renderers by sorting layer/order, then hierarchy
        ls.sort(key=lambda l: (l["sorting"], l["sibling"]) if l["component"] == "SkeletonAnimation" else (0, 0, l["sibling"]))
        act = [l for l in ls if l["active"] and l["enabled"]]
        space = {json.dumps([l[k] for k in ("position", "anchored", "rotation", "scale", "data_scale", "flip", "component")])
                 for l in act}
        stems = [re.sub(r"\.json$", "", l["skeleton"].replace("\\", "/").rsplit("/", 1)[-1]) for l in act]
        pre = stems[0] if stems else ""
        for s in stems[1:]:
            while not s.startswith(pre):
                pre = pre[:-1]
        name = pre.rstrip("_- ") or (stems[-1] if stems else prefab)  # no common prefix: the front layer's name
        out.append({"name": name, "prefab": prefab, "parent": "/".join(parent), "same_space": len(space) == 1 and len(act) > 1,
                    "layers": ls})
    return dedupe(out)
