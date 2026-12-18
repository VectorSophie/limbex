"""Raw particle data, preserved for later rendering: every ParticleSystem a prefab reaches with its renderer, transform
chain and object path, the materials (shader name + saved properties), their textures (PNG) and meshes (OBJ), plus
the effect windows of each action/variant (when each effect object is switched on). Nothing here simulates."""
import json
import os
import re

from . import identities, rigs


def _pp(v):
    return rigs._pp(v) if isinstance(v, dict) else (0, 0)


def _chain(o):
    """Local position/rotation/scale from the object's GameObject up to the prefab root."""
    out = []
    try:
        go = identities._target(o, *_pp(o.read_typetree()["m_GameObject"]))
        tr = next(c for c in (identities._target(go, *_pp(x.get("component", x))) for x in go.read_typetree()["m_Component"])
                  if c is not None and c.type.name in ("Transform", "RectTransform"))
        while tr is not None:
            t = tr.read_typetree()
            out.append({k: t.get(k) for k in ("m_LocalPosition", "m_LocalRotation", "m_LocalScale")})
            tr = identities._target(tr, *_pp(t["m_Father"])) if _pp(t["m_Father"])[1] else None
    except Exception:
        pass
    return out


def _shader_name(sh):
    try:
        return sh.read_typetree()["m_ParsedForm"]["m_Name"]
    except Exception:
        return sh.peek_name() if sh is not None else None


def collect(reached):
    """-> (systems, materials {id: {...}}, textures {id: object}, meshes {id: object})."""
    systems, mats, texs, meshes = [], {}, {}, {}
    for o in reached.values():
        if o.type.name != "ParticleSystem":
            continue
        try:
            t = o.read_typetree()
            go = identities._target(o, *_pp(t["m_GameObject"]))
            comps = [identities._target(go, *_pp(x.get("component", x))) for x in go.read_typetree()["m_Component"]]
        except Exception:
            continue
        rend = next((c for c in comps if c is not None and c.type.name == "ParticleSystemRenderer"), None)
        rt = rend.read_typetree() if rend is not None else None
        ids = []
        for m in (rt or {}).get("m_Materials") or []:
            mo = identities._target(rend, *_pp(m)) if _pp(m)[1] else None
            if mo is None:
                continue
            ids.append(str(mo.path_id))
            if str(mo.path_id) in mats:
                continue
            mt = mo.read_typetree()
            props = mt.get("m_SavedProperties") or {}
            tex = {}
            for name, env in props.get("m_TexEnvs") or []:
                to = identities._target(mo, *_pp(env.get("m_Texture"))) if _pp(env.get("m_Texture"))[1] else None
                if to is not None:
                    texs[to.path_id] = to
                    tex[name] = {"texture": str(to.path_id), "name": to.peek_name(), "scale": env.get("m_Scale"), "offset": env.get("m_Offset")}
            sh = identities._target(mo, *_pp(mt.get("m_Shader"))) if _pp(mt.get("m_Shader"))[1] else None
            mats[str(mo.path_id)] = {"name": mt.get("m_Name"), "shader": _shader_name(sh), "textures": tex,
                                     "floats": dict(props.get("m_Floats") or []), "colors": dict(props.get("m_Colors") or []),
                                     "keywords": mt.get("m_ValidKeywords") or mt.get("m_ShaderKeywords")}
        mesh_refs = [(rend, (rt or {}).get(k)) for k in ("m_Mesh", "m_Mesh1", "m_Mesh2", "m_Mesh3")] + [(o, (t.get("ShapeModule") or {}).get("m_Mesh"))]
        mids = []
        for owner, ref in mesh_refs:
            mo = identities._target(owner, *_pp(ref)) if owner is not None and _pp(ref)[1] else None
            if mo is not None:
                meshes[mo.path_id] = mo
                mids.append(str(mo.path_id))
        systems.append({"path": identities._path(o), "transform": _chain(o), "system": t, "renderer": rt, "materials": ids, "meshes": mids})
    return systems, mats, texs, meshes


def _safe(s):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s)).strip("_") or "_"


def write(reached, out_dir, timing=()):
    """Writes systems.json (systems + materials), textures/*.png, meshes/*.obj, timing.json. -> written paths."""
    systems, mats, texs, meshes = collect(reached)
    if not systems:
        return []
    os.makedirs(out_dir, exist_ok=True)
    files = []
    tdir, mdir = os.path.join(out_dir, "textures"), os.path.join(out_dir, "meshes")
    for pid, to in texs.items():
        try:
            im = to.read().image
            os.makedirs(tdir, exist_ok=True)
            f = os.path.join(tdir, f"{_safe(to.peek_name())}_{pid & 0xffffffff:x}.png")
            im.save(f, compress_level=4); files.append(f)
        except Exception:
            pass  # a texture in a bundle the user doesn't have: the material still names it
    for pid, mo in meshes.items():
        try:
            obj = mo.read().export()
            os.makedirs(mdir, exist_ok=True)
            f = os.path.join(mdir, f"{_safe(mo.peek_name())}_{pid & 0xffffffff:x}.obj")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(obj)
            files.append(f)
        except Exception:
            pass
    for name, data in (("systems.json", {"note": "raw Unity ParticleSystem data; not simulated by limbex",
                                         "systems": systems, "materials": mats}), ("timing.json", list(timing))):
        f = os.path.join(out_dir, name)
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, default=str)
        files.append(f)
    return files


def export_entity(sources, folder, out, want=None, png="fast", labels=None, anim=None):
    """Worker: the particle data of every source prefab under out/folder/particles[/<form>]/."""
    import tempfile
    from . import preview, unity
    if want is not None and "particles" not in want:
        return {"files": [], "counts": {}}
    files = []
    with tempfile.TemporaryDirectory() as tmp:
        groups = {}
        for b, pid, action, ctx, *form in sources:
            form = form[0] if form else None
            root = next((o for o in unity.load(b).objects if o.path_id == pid), None)
            if root is None:
                continue
            g = groups.setdefault(form, {"reached": {}, "timing": []})
            g["reached"].update(identities._reachable(root))
            r = preview.make_anim(b, pid, tmp, *(ctx or (None, (), None, None)), action)
            g["timing"] += [{"action": c["action"], "variant": c.get("variant"), "timelines": c.get("timelines"), "effects": c.get("effects", [])}
                            for c in r["clips"] if c.get("action") and c.get("timeline")]
        for form, g in groups.items():
            d = os.path.join(out, folder, "particles", *([_safe(form)] if form else []))
            files += [{"path": f, "bundle": sources[0][0], "path_id": sources[0][1], "role": "derived"} for f in write(g["reached"], d, g["timing"])]
    return {"files": files, "counts": {"particles": len(files)}}
