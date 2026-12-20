"""Shared by enemies and abnormalities: one entity per appearance prefab (what people browse visually), named by the
units whose static data points at it (localization Enemies); prefabs no unit points at stay browsable under their
internal name. Battle sprites, animations and particle data come from the prefab like an identity's."""
import os
import re

from . import ContentGroup, Entity, Facet, Job, label
from .. import identities, unity

CONTENTS = (("sprites", {"en": "Battle sprites", "kr": "전투 스프라이트", "jp": "戦闘スプライト"}, True),
            ("animations", {"en": "Animations", "kr": "애니메이션", "jp": "アニメーション"}, False),
            ("particles", {"en": "Particle data", "kr": "파티클 데이터", "jp": "パーティクルデータ"}, False),
            ("companions", {"en": "Companion units", "kr": "동반 유닛", "jp": "随伴ユニット"}, False),
            ("spine", {"en": "Spine", "kr": "스파인", "jp": "Spine"}, True))
SKIP_KEYWORDS = {"SMALL", "BASE_APPEARANCE"}


MODE_TABLES = {"battle-story": "story", "battle-ab": "story", "battle-dungeon": "story", "battle-mirrordungeon": "mirror_dungeon",
               "battle-railway-dungeon": "railway", "battle-bossraid": "reflectrial", "battle-exp-dungeon": "luxcavation",
               "battle-thread-dungeon": "luxcavation"}


def build(kind, units, loc, cat, dirs, refs=None):
    """units: static-data entries with "appearance" (each may carry "_format": regular / focused / support); dirs:
    container folders whose *Appearance prefabs are this kind's even when no unit names them; refs: {appearance key:
    {"kind", "key"}} for units that borrow another entity's model (no prefab of their own)."""
    by_app = {}
    for u in units:
        if u.get("appearance"):
            by_app.setdefault(u["appearance"], []).append(u)
    prefabs = {}
    for r in (cat.select(type="GameObject", name_glob="*Appearance") if cat is not None else []):
        if r[4].endswith(".prefab") and (r[3] in by_app or any(f"/{d}/" in r[4] for d in dirs)) and "/Fools_" not in r[4]:
            prefabs.setdefault(r[3], r[4])
    lower = {k.lower(): k for k in prefabs}
    for app in [a for a in by_app if a not in prefabs and a.lower() in lower]:  # a unit naming its prefab in another case
        for u in by_app[app]:
            u["appearance"] = lower[app.lower()]  # later passes (encounters, grouping) see the prefab's own name
        by_app.setdefault(lower[app.lower()], []).extend(by_app.pop(app))
    for app in list(by_app):  # prefabs whose names don't end in "Appearance" (Choi's "...Appearance2p", "400003_QueenOfHatred")
        if app not in prefabs and cat is not None and not (refs and app in refs):
            r = next((r for r in cat.select(type="GameObject", name_glob=app) if r[3] == app and r[4].endswith(".prefab")), None)
            if r:
                prefabs[app] = r[4]
    for app in refs or {}:
        prefabs.setdefault(app, None)
    out = []
    for app in sorted(prefabs):
        us = by_app.get(app, [])
        names, seen = {}, []
        for u in us:
            table = "Assist" if u.get("_format") == "support" else "Enemies"
            nid = u.get("nameID") or u["id"]  # focused units often share a name entry
            n = {lang: (loc.get(lang, {}).get(table, {}).get(nid) or loc.get(lang, {}).get(table, {}).get(u["id"]) or {}).get("name")
                 for lang in ("en", "kr", "jp")}
            n = {k: " ".join(v.split()) for k, v in n.items() if v and v.strip()}
            if n:
                names = names or n
                if n.get("en") not in seen:
                    seen.append(n.get("en"))
        kw = sorted({k for u in us for k in u.get("unitKeywordList") or [] if k not in SKIP_KEYWORDS})
        assoc = sorted({a for u in us for a in u.get("associationList") or []})
        lab = lambda t, k, bare: {lang: v for lang in ("en", "kr", "jp") if (v := label(loc, t, k, lang))} or {"en": bare}  # noqa: E731
        risk = next((u.get("classType") for u in us if u.get("classType")), None)
        data = {"units": [{"id": u["id"], "level": u.get("level"), "format": u.get("_format")} for u in us], "also": seen[1:],
                "container": prefabs[app],
                "traits": {k: lab("UnitKeyword", f"UnitKeyword_{k}", k) for k in kw},
                "associations": {a: lab("AssociationName", f"associationName_{a}", a) for a in assoc},
                "risk": {"ZYAIN": "ZAYIN"}.get(risk, risk),  # the game's data spells it both ways
                "sin": next((u.get("attributeType") for u in us if u.get("attributeType")), None)}
        if refs and app in refs:
            data["ref"] = refs[app]
        m = re.match(r"\d+", app)
        out.append(Entity(kind, app, names or {"en": app[:-len("Appearance")]}, (0 if names else 1, int(m[0]) if m else 0, app), data))
    return out


def facets(e, which):
    d, out = e.data, []
    if "association" in which:
        out += [Facet("association", a, lab) for a, lab in d["associations"].items()]
    if "trait" in which:
        out += [Facet("trait", k, lab) for k, lab in d["traits"].items()]
    if "risk" in which and d.get("risk"):
        out.append(Facet("risk", d["risk"], {lang: d["risk"] for lang in ("en", "kr", "jp")}))
    if "sin" in which and d.get("sin"):
        out.append(Facet("sin", d["sin"], {lang: d["sin"].title() for lang in ("en", "kr", "jp")}))
    return out


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def anim_sources(db, e):
    r = next((r for r in db.select(type="GameObject", name_glob=e.key) if r[4] == e.data["container"]), None)
    return [(r[0], r[1], None, None)] if r else []


def anim_source(db, e):
    s = anim_sources(db, e)
    return s[0][:2] if s else None


def plan(db, e, sub, kind):
    from .. import curated
    srcs = anim_sources(db, e)
    if not srcs:
        return []
    b, pid = srcs[0][:2]
    size = os.path.getsize(b) if os.path.exists(b) else 0
    jobs = [Job(b, b, size, "limbex.kinds._unit:export_sprites", {"bundle": b, "path_id": pid, "folder": sub, "out": None, "want": None,
                                                                   "png": "fast"}, db.dep_bytes(b))]
    if any(r[2] == "TextAsset" and r[3].endswith(".atlas") for r in db.select(bundle=b)):  # a Spine atlas in its bundle
        jobs.append(Job(f"{b}#spine:{e.key}", b, size, "limbex.kinds._unit:export_spine",
                        {"bundle": b, "path_id": pid, "folder": sub, "out": None, "want": None, "png": "fast"}, db.dep_bytes(b)))
    for what, fn in (("animations", "limbex.render:export_entity"), ("particles", "limbex.particles:export_entity")):
        jobs.append(Job(f"{b}#{what}", b, size, fn, {"sources": [[b, pid, None, None]], "folder": sub, "out": None, "want": None,
                                                    "png": "fast", "anim": None, "labels": {"entry": curated.load(kind, e.key)}}, db.dep_bytes(b)))
    return jobs


def export_sprites(bundle, path_id, folder, out, want=None, png="fast"):
    """Worker: every sprite the prefab reaches (its renderers' and clips' frames) under out/folder/sprites/."""
    if want is not None and "sprites" not in want:
        return {"files": [], "counts": {}}
    unity.PNG_LEVEL = unity.PNG_LEVELS[png]
    root = next((o for o in unity.load(bundle).objects if o.path_id == path_id), None)
    files = []
    for o in (identities._reachable(root).values() if root is not None else []):
        if o.type.name == "Sprite":
            try:
                f = unity.save(o, os.path.join(out, folder, "sprites", unity.safe_name(o)))
            except Exception:
                continue
            files.append({"path": f, "bundle": unity.CAB_MAP.get(o.assets_file.name.lower(), bundle), "path_id": o.path_id, "role": "owns"})
    return {"files": files, "counts": {"sprites": len(files)}}


def export_spine(bundle, path_id, folder, out, want=None, png="fast"):
    """Worker: the Spine rigs a prefab reaches (skeleton and atlas TextAssets, the pages the atlas names), through the
    identity Spine pipeline: paired by name, filed by renderer (spine/sd, spine/illustration), rig files. Used by
    enemies animated in Spine (isSpineAnim 1: the Red Buddha, Jeanne's third phase)."""
    from .. import rigs
    if want is not None and "spine" not in want:
        return {"files": [], "counts": {}}
    unity.PNG_LEVEL = unity.PNG_LEVELS[png]
    root = next((o for o in unity.load(bundle).objects if o.path_id == path_id), None)
    reached = identities._reachable(root) if root is not None else {}
    texts = [o for o in reached.values() if o.type.name == "TextAsset"]
    if not any((o.peek_name() or "").endswith(".atlas") for o in texts):
        return {"files": [], "counts": {}}
    pages = set()
    for o in texts:
        if (o.peek_name() or "").endswith(".atlas"):
            s = o.read().m_Script
            s = s if isinstance(s, str) else s.decode("utf-8", "replace")
            pages |= {ln.strip()[:-4] for ln in s.splitlines() if ln.strip().endswith(".png")}
    pages_objs = [o for o in root.assets_file.objects.values() if o.type.name == "Texture2D" and o.peek_name() in pages]
    records, paths, failures = [], {}, []
    for o in texts + pages_objs:
        try:
            f = unity.save(o, os.path.join(out, folder, "spine", unity.safe_name(o)))
        except Exception as ex:  # recorded, not fatal
            failures.append({"name": o.peek_name(), "error": f"{type(ex).__name__}: {ex}"})
            continue
        paths[identities._key(o)] = f
        records.append({"path": f, "bundle": unity.CAB_MAP.get(o.assets_file.name.lower(), bundle), "path_id": o.path_id, "role": "owns"})
    objs = list(reached.values()) + pages_objs
    identities.pair_atlases(objs, paths, records)
    identities.sort_spine(objs, paths, records, list(identities.SPINE_KINDS))
    n = 0
    for r in rigs.find(objs, paths, identities._target, identities._key):
        identities.write_rig(r, records, bundle)
        n += 1
    return {"files": records, "counts": {"spine": len(records), "rigs": n, **({"failures": failures} if failures else {})}}


def thumb_source(db, e, variant="ut1"):
    """The unit portrait (<appearance or unit id>_portrait)."""
    m = re.match(r"\d+\w?", e.key)
    for k in ([m[0]] if m else []) + [str(u["id"]) for u in e.data["units"]]:
        r = next((r for r in db.select(type="Sprite", name_glob=f"{k}_portrait") if "/Portrait/" in r[4]), None)
        if r:
            return r[0], r[1]
    s = anim_source(db, e)  # no portrait: the prefab (make_thumb takes its largest sprite)
    return s if s else None
