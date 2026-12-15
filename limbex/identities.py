"""Per-identity battle art: skill icons, poses (her own sprite sheet only), portraits, fx, clips, Spine, other.
Some identities share one game bundle (Ishmael's 10801-10804); there each gets only what its own model points at."""
import collections
import glob
import os
import re
import shutil

from . import unity

POSE = re.compile(r"(?i)(skill|idle|move|dead|dmg|gud|guard|miss|evade)")
TYPES = {"Sprite": "poses", "TextAsset": "spine", "Texture2D": "spine", "AnimationClip": "clips"}


def plan(rows, sinner, only_ids=None):
    """-> list of job dicts, one per identity of this sinner (or only those in only_ids)."""
    pre = re.compile(rf"(?:^|/)({sinner.identity_prefix}\d\d)_[^_/]+_(\w+?)Appear\w*\.prefab$")
    found = {}
    for b, _, t, n, c in rows:
        m = pre.search(c)
        if t == "GameObject" and m and m[1] not in found:
            found[m[1]] = dict(id=m[1], folder=f"{m[1]}_{m[2]}", bundle=b, root=os.path.basename(c)[:-len(".prefab")])
    per_bundle = collections.Counter(j["bundle"] for j in found.values())
    icons = collections.defaultdict(list)  # skill icons: <identity id><2 digits>[_n], e.g. 1080801, 1080804_4
    for b, pid, t, n, c in rows:
        m = re.fullmatch(rf"({sinner.identity_prefix}\d\d)\d\d(_\d)?", n)
        if t == "Sprite" and m and m[1] in found:
            icons[m[1]].append((b, pid))
    return [dict(j, shared=per_bundle[j["bundle"]] > 1, icons=icons[i], names=f"(?i){sinner.alt}")
            for i, j in sorted(found.items()) if only_ids is None or i in only_ids]


SHARED_SHEETS = ("S1", "S2", "S3")  # Ishmael's 10801-10804 bundle: per-identity S1/S2/S3 + <Identity>_Common


def _own(sheet, job):
    """Her own sprite sheet: named with the identity id or the sinner's name, or one of the shared-bundle sheets."""
    return bool(sheet) and (job["id"] in sheet or re.search(job["names"], sheet) or sheet in SHARED_SHEETS
                            or sheet.endswith("_Common"))


def _key(o):
    return (id(o.assets_file), o.path_id)


def _target(o, fid, pid):
    """Object a PPtr in o points at, loading the bundle that holds it if needed. None if not in the user's cache."""
    sf = o.assets_file
    if fid == 0:
        return sf.objects.get(pid)
    try:
        cab = os.path.basename(sf.externals[fid - 1].path).lower()
    except IndexError:
        return None
    env = sf.environment
    f = env.get_cab(cab)
    if f is None and unity.CAB_MAP.get(cab):
        env.load_file(unity.CAB_MAP[cab], is_dependency=True)
        f = env.get_cab(cab)
    return f.objects.get(pid) if f is not None and hasattr(f, "objects") else None


def _refs(tree):
    st = [tree]
    while st:
        x = st.pop()
        if isinstance(x, dict):
            if x.get("m_PathID") and "m_FileID" in x:
                yield x["m_FileID"], x["m_PathID"]
            st.extend(x.values())
        elif isinstance(x, list):
            st.extend(x)


LEAVES = {"Sprite", "SpriteAtlas", "Texture2D", "Material", "Shader", "Mesh", "Font", "AudioClip"}


def _reachable(root):
    """Everything the identity's prefab points at, across bundles. Stops at sprites/sheets/textures so a shared
    sheet doesn't pull in another identity's sprites."""
    seen, st = {}, [root]
    while st:
        o = st.pop()
        if o is None or _key(o) in seen:
            continue
        seen[_key(o)] = o
        if o.type.name not in LEAVES:
            try:
                st.extend(_target(o, f, p) for f, p in _refs(o.read_typetree()))
            except Exception:
                pass
    return seen


def _sheet(o):
    """(sheet object, sheet name) of a sprite, or (None, None) for a loose sprite / sheet not in the cache."""
    try:
        a = unity.read(o).m_SpriteAtlas
        if a and a.path_id:
            t = _target(o, a.file_id, a.path_id)
            return (t, t.peek_name()) if t is not None else (None, None)
    except Exception:
        pass
    return (None, None)


def _sprite_dir(name, sheet_name, own_sheet, iid, has_own_sheet):
    """Bundles also carry other characters (Hanafuda's partner, Cromer in Pequod's): sort by source sheet."""
    if sheet_name:
        return "poses" if own_sheet else "other"
    if name.lower().startswith("fx"):
        return "fx"
    if name.startswith(iid):
        return "portraits"
    if POSE.match(name):  # loose pose: hers only if she has no sheet of her own (e.g. 10814)
        return "other" if has_own_sheet else "poses"
    return "other"


def export_one(job, out):
    d, n = os.path.join(out, job["folder"]), collections.Counter()
    env = unity.load(job["bundle"])
    objs = {o.path_id: o for o in env.objects}
    root = next((o for o in objs.values() if o.type.name == "GameObject" and o.peek_name() == job["root"]), None)
    reached = _reachable(root) if root is not None else {}
    sheet = {p: _sheet(o) for p, o in objs.items() if o.type.name == "Sprite"}
    main = id(root.assets_file) if root is not None else None
    own = {}  # sheet key -> sheet object: her sheets, wherever they live
    for o in reached.values():
        if o.type.name == "Sprite":
            t, nm = _sheet(o)
            # elsewhere only sheets with her id: borrowing one Base sprite mustn't pull in the whole Base sheet
            if t is not None and (_own(nm, job) if id(t.assets_file) == main else job["id"] in nm):
                own[_key(t)] = t
    if not job["shared"]:  # one identity per bundle: her named sheets here count even if no animation uses them
        own.update({_key(t): t for t, nm in sheet.values() if t is not None and _own(nm, job)})
    mine = {k[1] for k in reached if k[0] == id(root.assets_file)} if job["shared"] and root is not None else None
    for p, o in objs.items():
        t = o.type.name
        sub = TYPES.get(t)
        if not sub:
            continue
        st, sn = sheet.get(p, (None, None))
        if mine is not None and p not in mine and not (st is not None and _key(st) in own):
            continue
        try:
            if t == "Sprite":
                sub = _sprite_dir(o.peek_name() or "", sn, st is not None and _key(st) in own, job["id"], bool(own))
            unity.save(o, os.path.join(d, sub, unity.safe_name(o))); n[sub] += 1
        except Exception:
            n["failed"] += 1
    for k, t in own.items():  # her sheets in other bundles (e.g. Ricardo Heathcliff's OFF sheet)
        if k[0] == main:
            continue
        for o in t.assets_file.objects.values():
            if o.type.name == "Sprite":
                st, _ = _sheet(o)
                if st is not None and _key(st) == k:
                    try:
                        unity.save(o, os.path.join(d, "poses", unity.safe_name(o))); n["poses"] += 1
                    except Exception:
                        n["failed"] += 1
    by_bundle = collections.defaultdict(set)
    for b, pid in job["icons"]:
        by_bundle[b].add(pid)
    for b, pids in by_bundle.items():
        for o in unity.load(b).objects:
            if o.path_id in pids:
                unity.save(o, os.path.join(d, "skill_icons", unity.safe_name(o))); n["skill_icons"] += 1
    return job["folder"], dict(n)


def _link(src, dst):
    try:
        os.link(src, dst)
    except OSError:  # e.g. exFAT/FAT USB drives have no hard links
        shutil.copy2(src, dst)


def atlas_pages(base, rows):
    """Every .atlas under base needs its page PNGs beside it: fetch pages that live in other bundles, link ones
    exported elsewhere, and move non-page textures out of identities/*/spine/. Main process, after the exports."""
    tex = {}
    for b, pid, t, nm, c in rows:
        if t == "Texture2D":
            tex.setdefault(nm, (b, pid))
    fixed = missing = 0
    for a in glob.glob(os.path.join(base, "**", "*.atlas"), recursive=True):
        here = os.path.dirname(a)
        pages = re.findall(r"^(\S+)\.png\s*$", open(a, errors="replace").read(), re.M)
        for pg in pages:
            dst = os.path.join(here, pg + ".png")
            if os.path.exists(dst):
                continue
            near = next((f for f in (os.path.join(here, "..", s, pg + ".png") for s in ("textures", "sprites"))
                         if os.path.exists(f)), None)
            if near:
                _link(near, dst); fixed += 1
            elif pg in tex:
                b, pid = tex[pg]
                unity.save(next(o for o in unity.load(b).objects if o.path_id == pid), os.path.join(here, pg)); fixed += 1
            else:
                missing += 1
    for sp in glob.glob(os.path.join(base, "identities", "*", "spine")):  # spine/ = Spine data + its pages only
        pages = {p + ".png" for a in glob.glob(os.path.join(sp, "*.atlas"))
                 for p in re.findall(r"^(\S+)\.png\s*$", open(a, errors="replace").read(), re.M)}
        for f in glob.glob(os.path.join(sp, "*.png")):
            if os.path.basename(f) not in pages:
                dst = os.path.join(os.path.dirname(sp), "other", "textures")
                os.makedirs(dst, exist_ok=True)
                os.replace(f, os.path.join(dst, os.path.basename(f)))
    return fixed, missing
