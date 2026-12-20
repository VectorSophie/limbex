"""Per-identity battle art: skill icons, poses (her own sprite sheet only), portraits, fx, clips, Spine, other.
Some identities share one game bundle (Ishmael's 10801-10804); there each gets only what its own model points at."""
import collections
import glob
import json
import os
import re
import shutil

from . import characters, rigs, unity

POSE = re.compile(r"(?i)(skill|idle|move|dead|dmg|gud|guard|miss|evade)")
TYPES = {"Sprite": "poses", "TextAsset": "spine", "Texture2D": "spine", "AnimationClip": "clips"}


def plan(rows, sinner, only_ids=None):
    """-> list of job dicts, one per identity of this sinner (or only those in only_ids)."""
    # ids are 1<nn><xx> (10813), but event identities break the scheme (400032): match the asked-for ids exactly
    idre = "|".join(map(re.escape, sorted(only_ids))) if only_ids else rf"{sinner.identity_prefix}\d\d"
    pre = re.compile(rf"(?:^|/)({idre})_[^_/]+_(\w+?)Appear\w*\.prefab$")
    prefabs = collections.defaultdict(dict)  # id -> {root: bundle}
    for b, _, t, n, c in rows:
        m = pre.search(c)
        if t == "GameObject" and m:
            prefabs[m[1]].setdefault(os.path.basename(c)[:-len(".prefab")], (b, m[2]))
    found, forms = {}, []
    for i, ps in prefabs.items():
        main = min(ps, key=len)  # <id>_<Sinner>_<Name>Appearance; a second form appends _<Form> (Ride, Awaken, CastOff...)
        found[i] = dict(id=i, folder=f"{i}_{ps[main][1]}", bundle=ps[main][0], root=main)
        stem = main[:-len("Appearance")]
        for r, (b, _) in sorted(ps.items()):
            if r != main and r.startswith(stem + "_"):  # a form the main prefab never references: export it beside
                form = r[len(stem) + 1:].removesuffix("Appearance")
                forms.append(dict(found[i], folder=f"{found[i]['folder']}/forms/{form}", bundle=b, root=r, form=form))
    per_bundle = collections.Counter(j["bundle"] for j in found.values())
    icons = collections.defaultdict(list)  # skill icons: <identity id><2 digits>[_n], e.g. 1080801, 1080804_4
    for b, pid, t, n, c in rows:
        m = re.fullmatch(rf"({idre})\d\d(_\d)?", n)
        if t == "Sprite" and m and m[1] in found:
            icons[m[1]].append((b, pid))
    out = [dict(j, shared=per_bundle[j["bundle"]] > 1, icons=icons[i], names=f"(?i){sinner.alt}")
           for i, j in sorted(found.items()) if only_ids is None or i in only_ids]
    return out + [dict(f, shared=per_bundle[f["bundle"]] > 1, icons=[], names=f"(?i){sinner.alt}")
                  for f in forms if only_ids is None or f["id"] in only_ids]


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


def _reachable(root, trees=None):
    """Everything the identity's prefab points at, across bundles. Stops at sprites/sheets/textures so a shared
    sheet doesn't pull in another identity's sprites. trees: {key: typetree} to keep the parsed trees (an
    AnimationClip's is large; a caller reading it again would parse it twice)."""
    seen, st = {}, [root]
    while st:
        o = st.pop()
        if o is None or _key(o) in seen:
            continue
        seen[_key(o)] = o
        if o.type.name not in LEAVES:
            try:
                tt = o.read_typetree()
                if trees is not None and o.type.name == "AnimationClip":
                    trees[_key(o)] = tt
                st.extend(_target(o, f, p) for f, p in _refs(tt))
            except Exception:
                pass
    return seen


def _clip_use(reached):
    """Sprites her animation clips show, wherever stored: key -> (Sprite, {clip names})."""
    from .preview import clip_frames
    use = {}
    for o in reached.values():
        if o.type.name != "AnimationClip":
            continue
        try:
            frames = clip_frames(o)
        except Exception:
            continue
        for _, p, _ in frames:
            s = _target(o, p["m_FileID"], p["m_PathID"])
            if s is not None and s.type.name == "Sprite":
                use.setdefault(_key(s), (s, set()))[1].add(o.peek_name())
    return use


def classify(sheet_name, clip_names, own_sheet, chars, me):
    """-> (role, character): "owns" her art, "partner" another character drawn with her (named by its sheet, or by
    every clip it appears in: Hanafuda's Meursault), "shared" a common sheet she borrows from (Base_Common)."""
    return explain(sheet_name, clip_names, own_sheet, chars, me)[:2]


IDSHEET = re.compile(r"^1(\d\d)\d\d_")  # a sheet named with an identity id: 10707_Heathclif_Queequeg_SDAtlas


def explain(sheet_name, clip_names, own_sheet, chars, me, sinners=None, nn=None):
    """classify, plus (evidence for a partner, ambiguous: some but not all of its clips name another character).
    sinners: {"07": {lang: name}}; nn: her sinner's number. An identity id in the sheet name decides over names."""
    if own_sheet:
        return "owns", None, {}, False
    m = IDSHEET.match(sheet_name or "")
    if m and sinners and m[1] in sinners:
        if m[1] == nn:
            return "shared", None, {}, False  # her own sinner's other identity
        return "partner", sinners[m[1]], {"sheet": sheet_name, "identity": sheet_name[:5]}, False
    who = chars.find(sheet_name, me) if sheet_name else None
    if who:
        return "partner", who, {"sheet": sheet_name}, False
    named = [chars.find(c, me) for c in clip_names]
    if named and all(named) and len({n.get("en") for n in named}) == 1:
        return "partner", named[0], {"clips": sorted(clip_names)[:3]}, False
    return ("shared" if sheet_name else "owns"), None, {}, any(named)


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
    if name.startswith(iid):  # <id>_normal* = uptie 1 art, <id>_gacksung* = uptie 3
        return "portraits/ut3" if "_gacksung" in name else "portraits/ut1" if "_normal" in name else "portraits"
    if POSE.match(name):  # loose pose: hers only if she has no sheet of her own (e.g. 10814)
        return "other" if has_own_sheet else "poses"
    return "other"


GROUP = {"poses": "poses", "other": "poses", "clips": "poses", "spine": "spine", "portraits": "portraits", "fx": "fx",
         "skill_icons": "skill_icons"}  # output folder -> content group the user picks
ROLE = {"other": "references"}  # other characters' sprites her animations use (Hanafuda's partner); all else she owns


def export_unit(job, out, want=None, png="fast"):
    """App worker entry: -> {"files": [{path, bundle, path_id, role}], "counts": {...}}."""
    unity.PNG_LEVEL = unity.PNG_LEVELS[png]
    records = []
    _, counts = export_one(job, out, want, records)
    return {"files": records, "counts": counts}


def export_one(job, out, want=None, records=None):
    if want is not None:
        want = set(want)
        if want & {"spine_sd", "spine_art"}:
            want.add("spine")
        elif "spine" in want:  # presets saved before SD and illustration rigs were separate choices
            want |= {"spine_sd", "spine_art"}
    d, n = os.path.join(out, job["folder"]), collections.Counter()
    saved, paths, partners = set(), {}, {}

    def save(o, sub, role=None, who=None):
        if want is not None and GROUP.get(sub.split("/")[0], sub) not in want or _key(o) in saved:
            return
        saved.add(_key(o))
        f = paths[_key(o)] = unity.save(o, os.path.join(d, sub, unity.safe_name(o)))
        n[sub.split("/")[0]] += 1
        if records is not None:
            records.append(dict({"path": f, "bundle": unity.CAB_MAP.get(o.assets_file.name.lower(), job["bundle"]),
                                 "path_id": o.path_id, "role": role or ROLE.get(sub, "owns")}, **({"character": who} if who else {})))

    def try_save(o, *a):
        try:
            save(o, *a)
        except Exception as e:  # recorded, not fatal: one bad asset mustn't lose the rest of the identity
            n["failed"] += 1
            failures.append({"path_id": o.path_id, "name": o.peek_name(), "type": o.type.name, "error": f"{type(e).__name__}: {e}"})
    failures, excluded = [], []  # excluded: unrelated art in her bundle, for the audit
    env = unity.load(job["bundle"])
    objs = {o.path_id: o for o in env.objects}
    root = next((o for o in objs.values() if o.type.name == "GameObject" and o.peek_name() == job["root"]), None)
    reached = _reachable(root) if root is not None else {}
    use = _clip_use(reached)
    theirs = set()  # what the other identities in a shared bundle reach: shared, never owned twice
    for o in objs.values():
        if o.type.name == "GameObject" and o.peek_name() in (job.get("others") or ()):
            theirs |= set(_reachable(o))
    chars = characters.Characters(job.get("characters") or {})
    me = job.get("me") or []
    main = id(root.assets_file) if root is not None else None
    own = {}  # sheet key -> sheet object: her sheets, wherever they live
    for o in reached.values():
        if o.type.name == "Sprite":
            t, nm = _sheet(o)
            # elsewhere only sheets with her id: borrowing one Base sprite mustn't pull in the whole Base sheet
            if t is not None and (_own(nm, job) if id(t.assets_file) == main else job["id"] in nm):
                own[_key(t)] = t
    sheet = {p: _sheet(o) for p, o in objs.items() if o.type.name == "Sprite"}
    if not job["shared"]:  # one identity per bundle: her named sheets here count even if no animation uses them
        own.update({_key(t): t for t, nm in sheet.values() if t is not None and _own(nm, job)})

    def sprite(o, k):
        """Where a sprite goes: (sub, role, character), or None for someone else's art she never shows."""
        st, sn = _sheet(o)
        own_sheet = st is not None and _key(st) in own
        if k in use or k in reached:
            role, who, why, unsure = explain(sn, use[k][1] if k in use else (), own_sheet, chars, me, job.get("sinners"), job.get("nn"))
            if unsure:
                n["ambiguous"] += 1
            if role == "partner":
                partners[who.get("en")] = who
                # another character her frames draw (Hanafuda's Meursault): with her poses, his own folder
                return "poses/" + re.sub(r'[\\/:*?"<>|.]', "_", who.get("en") or "other"), "other_character", dict(who, evidence=why)
            return "poses", "shared" if k in theirs else role, None
        if own_sheet:
            return "poses", "owns", None
        if st is None:  # loose sprites in her bundle: named fx/portraits, or poses if she has no sheet (10814)
            sub = _sprite_dir(o.peek_name() or "", None, False, job["id"], bool(own))
            return (sub, "owns", None) if sub != "other" else None
        return None  # on someone else's sheet and never shown by her: unrelated

    mine = {k[1] for k in reached if k[0] == id(root.assets_file)} if job["shared"] and root is not None else None
    for p, o in objs.items():
        t = o.type.name
        sub = TYPES.get(t)
        if not sub:
            continue
        k = _key(o)
        if t == "Sprite":
            where = sprite(o, k)
            if where is not None:
                try_save(o, *where)
            elif len(excluded) < 500:
                excluded.append({"name": o.peek_name(), "sheet": sheet.get(p, (None, None))[1]})
            continue
        if mine is not None and p not in mine:
            continue
        try_save(o, sub, "shared" if k in theirs else None)
    for k, t in own.items():  # her sheets in other bundles (e.g. Ricardo Heathcliff's OFF sheet)
        if k[0] == main:
            continue
        for o in t.assets_file.objects.values():
            if o.type.name == "Sprite":
                st, _ = _sheet(o)
                if st is not None and _key(st) == k:
                    try_save(o, "poses")
    for k, (o, _) in use.items():  # what her clips show, wherever it is stored
        if k not in saved:
            try_save(o, *sprite(o, k))
    if want is None or "poses" in want:
        n["timelines"] = write_timelines(reached, d, records if records is not None else [], job["bundle"])
    if want is None or "spine" in want:
        pair_atlases(objs.values(), paths, records if records is not None else [])
        sort_spine(objs.values(), paths, records if records is not None else [],
                   [k for k, g in (("illustration", "spine_art"), ("sd", "spine_sd")) if want is None or g in want])
        for r in rigs.find(objs.values(), paths, _target, _key):
            write_rig(r, records, job["bundle"]); n["rigs"] += 1
    by_bundle = collections.defaultdict(set)
    for b, pid in job["icons"]:
        by_bundle[b].add(pid)
    for b, pids in by_bundle.items():
        for o in unity.load(b).objects:
            if o.path_id in pids:
                try_save(o, "skill_icons")
    if partners:
        n["partner_names"] = sorted(partners)
    if excluded:
        n["excluded"] = excluded
    return job["folder"], dict(n, failures=failures) if failures else dict(n)


PAGE = re.compile(r"^([^:\n]+?)\.png[ \t]*$", re.M)  # atlas page lines; names may contain spaces


def relocate(records, src, dst):
    """Move a file and keep the records pointing at it."""
    os.replace(src, dst)
    for r in records or ():
        if os.path.normpath(r["path"]) == os.path.normpath(src):
            r["path"] = dst


def casefold_unique(base, records=None):
    """Names that differ only in case (10808 has Ahab_ism.* and ahab_ism.*) overwrite each other on Windows, macOS
    and in ZIPs opened there. Rename the later one with its siblings (.json/.atlas/.skel/.rig.json) or, for an atlas
    page, rewrite the atlas that names it."""
    for here, _, files in os.walk(base):
        while True:
            seen, loser = {}, None
            for f in sorted(os.listdir(here)):
                if f.casefold() in seen:
                    loser = f; break
                seen[f.casefold()] = f
            if loser is None:
                break
            taken = {f.casefold() for f in os.listdir(here)}
            if loser.lower().endswith(".png"):
                stem, k = loser[:-4], 2
                while f"{stem}-{k}.png".casefold() in taken:
                    k += 1
                new = f"{stem}-{k}.png"
                for a in glob.glob(os.path.join(glob.escape(here), "*.atlas")):
                    t = open(a, encoding="utf-8", errors="surrogateescape").read()
                    t2 = re.sub(rf"(?m)^{re.escape(loser)}([ \t]*)$", lambda m: new + m.group(1), t)
                    if t2 != t:
                        open(a, "w", encoding="utf-8", errors="surrogateescape").write(t2)
                relocate(records, os.path.join(here, loser), os.path.join(here, new))
                continue
            stem = loser.split(".", 1)[0]
            k = 2
            while any(f"{stem}-{k}{e}".casefold() in taken for e in (".json", ".atlas", ".skel", ".rig.json")):
                k += 1
            for f in os.listdir(here):
                if f.split(".", 1)[0] == stem and not f.lower().endswith(".png"):
                    relocate(records, os.path.join(here, f), os.path.join(here, f"{stem}-{k}" + f[len(stem):]))
            for rj in glob.glob(os.path.join(glob.escape(here), "*.rig.json")):  # rig descriptions name layer files
                t = open(rj, encoding="utf-8").read()
                t2 = re.sub(rf'"{re.escape(stem)}(\.(?:json|atlas))"', rf'"{stem}-{k}\1"', t)
                if t2 != t:
                    open(rj, "w", encoding="utf-8").write(t2)


def combine_rigs(base, records=None, moved=None):
    """Every <name>.rig.json under base whose layers share one space -> one complete skeleton (.json/.atlas, own page
    names) under the main layer's name; the game's separate layers move to layers/ as raw assets. Otherwise the rig
    file says why not and the layers stay where they are. records: list new files go in; moved: every record whose
    path must follow a move (defaults to records)."""
    add = records.append if records is not None else (lambda r: None)
    moved = records if moved is None else moved
    for rj in glob.glob(os.path.join(glob.escape(base), "**", "*.rig.json"), recursive=True):
        here, rig = os.path.dirname(rj), json.load(open(rj, encoding="utf-8"))
        act = [l for l in rig["layers"] if l.get("active", True) and l.get("enabled", True)]
        why = None
        if len(act) < 2 <= len([l for l in rig["layers"] if l.get("active", True)]):
            why = "the game switches between these skeletons (their renderers are off by default), it doesn't draw them together"
        files = [os.path.join(here, f) for l in act for f in (l["skeleton"], *l["atlas"])]
        if why is None and len(act) < 2:
            why = "fewer than two active layers"
        if why is None and not all(os.path.exists(f) for f in files):
            why = "a layer's files weren't exported"
        if why is None:
            try:
                layers = [rigs.Layer(os.path.basename(l["skeleton"])[:-5], json.load(open(os.path.join(here, l["skeleton"]), encoding="utf-8-sig")),
                                     "\n\n".join(open(os.path.join(here, a), encoding="utf-8-sig").read() for a in l["atlas"])) for l in act]
                starts = [l.get("animation") for l in act]
                start = None
                if len({x for x in starts if x}) > 1:  # each layer starts on its own animation: one that plays all of them
                    start = "start"
                    while any(start in L.data.get("animations", {}) for L in layers):
                        start += "_"
                    for L, a in zip(layers, starts):
                        if a in (L.data.get("animations") or {}):
                            L.data["animations"][start] = L.data["animations"][a]
                if not rig.get("same_space"):  # placed separately: exact only as a static offset/scale per layer
                    main = max(range(len(layers)), key=lambda i: len(layers[i].data.get("slots") or []))
                    try:
                        for L, pl in zip(layers, rigs.placements(act, main)):
                            L.place = pl
                    except (KeyError, TypeError, ZeroDivisionError):
                        raise rigs.Unsupported("the game draws these layers placed separately (different offsets, scales or renderers)")
                d, atlas = rigs.combine(layers)
                pages = [m.group(1) for m in PAGE.finditer(atlas)]
                if not all(os.path.exists(os.path.join(here, p + ".png")) for p in pages):
                    raise rigs.Unsupported("an atlas page is missing")
                # the complete skeleton takes the main layer's name; the game's own layers move to layers/
                name = max(layers, key=lambda L: len(L.data.get("slots") or [])).name
                lay_dir = os.path.join(here, "layers")
                os.makedirs(lay_dir, exist_ok=True)
                mine = {os.path.normpath(f) for f in files}
                others = [a for a in glob.glob(os.path.join(glob.escape(here), "*.atlas")) if os.path.normpath(a) not in mine]
                keep = {pg for a in others for pg in PAGE.findall(open(a, encoding="utf-8", errors="replace").read())}
                for pg in dict.fromkeys(pages):  # pages: moved with their layer, or linked if another skeleton uses them
                    src, dst = os.path.join(here, pg + ".png"), os.path.join(lay_dir, pg + ".png")
                    if pg in keep:
                        _link(src, dst)
                    else:
                        relocate(moved, src, dst)
                for f in files:
                    relocate(moved, f, os.path.join(lay_dir, os.path.basename(f)))
                for l in act:
                    l["skeleton"] = "layers/" + os.path.basename(l["skeleton"])
                    l["atlas"] = ["layers/" + os.path.basename(a) for a in l["atlas"]]
                    own = l["skeleton"][:-5] + ".atlas"  # runtimes pair by name: a layer opened on its own needs one
                    if len(l["atlas"]) == 1 and l["atlas"][0] != own and not os.path.exists(os.path.join(here, own)):
                        shutil.copyfile(os.path.join(here, l["atlas"][0]), os.path.join(here, own))
                        add({"path": os.path.join(here, own), "bundle": "", "path_id": 0, "role": "references",
                             "sources": [os.path.join(here, l["atlas"][0])]})
                        l["atlas"] = [own]
                files = [os.path.join(lay_dir, os.path.basename(f)) for f in files]
                rename, k = {}, 1
                for p in dict.fromkeys(pages):  # names nothing in this folder uses yet (another skeleton may keep a page)
                    while os.path.exists(os.path.join(here, (n := name + ("" if k == 1 else f"_{k}")) + ".png")):
                        k += 1
                    rename[p] = n; k += 1
                atlas = PAGE.sub(lambda m: rename[m.group(1)] + m.group(0)[len(m.group(1)):], atlas)  # all at once: no chains
                for p, new in rename.items():
                    dst = os.path.join(here, new + ".png")
                    _link(os.path.join(lay_dir, p + ".png"), dst)
                    add({"path": dst, "bundle": "", "path_id": 0, "role": "references", "sources": [os.path.join(lay_dir, p + ".png")]})
                for ext, text in ((".json", rigs.dumps(d)), (".atlas", atlas)):
                    f = os.path.join(here, name + ext)
                    with open(f, "w", encoding="utf-8") as fh:
                        fh.write(text)
                    add({"path": f, "bundle": "", "path_id": 0, "role": "derived", "sources": files})
                rig["combined"] = {"skeleton": name + ".json", "atlas": name + ".atlas",
                                   "animation": start or next((x for x in starts if x), None)}
            except (rigs.Unsupported, KeyError, ValueError) as e:
                why = f"can't be folded into one skeleton exactly: {e}"
        if why:
            rig["combined"], rig["why"] = None, why
        with open(rj, "w", encoding="utf-8") as fh:
            fh.write(rigs.dumps(rig))


def pair_atlases(objects, paths, records):
    """Files pair a skeleton with its atlas by name (runtimes, Godot users, our converter); the game pairs them in a
    SkeletonDataAsset, 149 of them under different names ("skeleton" + "04_seven_ryoshu.atlas"). The skeleton takes its
    atlas's name; an atlas that dresses several skeletons (or a name already taken) is copied under the skeleton's."""
    pairs = []
    for o in objects:
        if o.type.name != "MonoBehaviour":
            continue
        try:
            t = o.read_typetree()
            if "skeletonJSON" not in t or len(t.get("atlasAssets") or []) != 1:
                continue
            js, aa = _target(o, *rigs._pp(t["skeletonJSON"])), _target(o, *rigs._pp(t["atlasAssets"][0]))
            at = _target(aa, *rigs._pp(aa.read_typetree().get("atlasFile"))) if aa is not None else None
        except Exception:
            continue
        if js is not None and at is not None and _key(js) in paths and _key(at) in paths:
            pairs.append((_key(js), paths[_key(at)]))
    users = collections.Counter(a for _, a in pairs)
    stem = lambda p: os.path.basename(p).rsplit(".", 1)[0]  # noqa: E731
    for k, atlas in pairs:
        js = paths[k]
        if stem(js) == stem(atlas) or not os.path.exists(js):
            continue
        new = os.path.join(os.path.dirname(js), stem(atlas) + ".json")
        rec = next((r for r in records if r["path"] == js), None)
        if users[atlas] == 1 and not os.path.exists(new):
            os.replace(js, new)
            paths[k] = new
            if rec:
                rec["path"] = new
        elif not os.path.exists(js[:-5] + ".atlas"):
            shutil.copyfile(atlas, js[:-5] + ".atlas")
            src = next((r for r in records if r["path"] == atlas), {})
            records.append(dict(src, path=js[:-5] + ".atlas"))


SPINE_KINDS = ("illustration", "sd")  # spine/illustration: uptie art (SkeletonGraphic, <id>_gacksung); spine/sd: battle sprite


def sort_spine(objects, paths, records, keep=SPINE_KINDS):
    """File each skeleton by the renderer the game draws it with: a SkeletonGraphic (UI canvas: the uptie
    illustration) -> spine/illustration/, a SkeletonAnimation (the battle/standing SD) -> spine/sd/. Its atlas
    (same name, see pair_atlases) and pages move with it; skeletons no renderer uses stay in spine/."""
    where = {}
    for o in objects:
        if o.type.name != "MonoBehaviour":
            continue
        try:
            t = o.read_typetree()
            if "skeletonDataAsset" not in t or not rigs._pp(t["skeletonDataAsset"])[1]:
                continue
            sda = _target(o, *rigs._pp(t["skeletonDataAsset"]))
            js = _target(sda, *rigs._pp(sda.read_typetree().get("skeletonJSON"))) if sda is not None else None
        except Exception:
            continue
        if js is not None and _key(js) in paths:
            where.setdefault(_key(js), "illustration" if "startingAnimation" in t else "sd")
    moved = {}
    for k, kind in where.items():
        js = paths[k]
        here = os.path.dirname(js)
        if os.path.basename(here) != "spine" or not os.path.exists(js):
            continue
        dst = os.path.join(here, kind)
        atlas = js[:-5] + ".atlas"
        pages = PAGE.findall(open(atlas, encoding="utf-8", errors="replace").read()) if os.path.exists(atlas) else []
        if kind not in keep:  # the user didn't pick this kind of rig: it was only saved to tell which is which
            gone = {os.path.normpath(f) for f in [js, atlas]}
            for f in gone:
                if os.path.exists(f):
                    os.remove(f)
            left = {pg for a in glob.glob(os.path.join(glob.escape(here), "*.atlas"))
                    for pg in PAGE.findall(open(a, encoding="utf-8", errors="replace").read())}
            for pg in pages:
                f = os.path.join(here, pg + ".png")
                if pg not in left and os.path.exists(f):
                    os.remove(f); gone.add(os.path.normpath(f))
            records[:] = [r for r in records if os.path.normpath(r["path"]) not in gone]
            for kk in [kk for kk, v in paths.items() if os.path.normpath(v) in gone]:
                del paths[kk]
            continue
        os.makedirs(dst, exist_ok=True)
        for f in [js, atlas]:
            if os.path.exists(f):
                relocate(records, f, os.path.join(dst, os.path.basename(f)))
                moved[os.path.normpath(f)] = os.path.join(dst, os.path.basename(f))
        others = {pg for a in glob.glob(os.path.join(glob.escape(here), "*.atlas"))
                  for pg in PAGE.findall(open(a, encoding="utf-8", errors="replace").read())}
        for pg in pages:
            src = os.path.join(here, pg + ".png")
            if os.path.exists(src):
                if pg in others:  # another skeleton still here needs it too
                    _link(src, os.path.join(dst, pg + ".png"))
                    records.append(dict(next((r for r in records if r["path"] == src), {}), path=os.path.join(dst, pg + ".png")))
                else:
                    relocate(records, src, os.path.join(dst, pg + ".png"))
                    moved[os.path.normpath(src)] = os.path.join(dst, pg + ".png")
    for kk, v in list(paths.items()):  # rigs.find reads skeletons and atlases through these
        paths[kk] = moved.get(os.path.normpath(v), v)


def _cls(o):
    """Script class of a MonoBehaviour (TimelineAsset, AnimationTrack...), else the Unity type."""
    if o.type.name != "MonoBehaviour":
        return o.type.name
    try:
        sc = _target(o, *rigs._pp(o.read_typetree().get("m_Script")))
        return sc.read_typetree().get("m_ClassName") if sc is not None else "MonoBehaviour"
    except Exception:
        return "MonoBehaviour"


def _path(o):
    """Transform path of the GameObject o is (or sits on), below the prefab root: "" for the root itself."""
    try:
        t = o.read_typetree()
        go = o if o.type.name == "GameObject" else _target(o, *rigs._pp(t["m_GameObject"]))
        gt = go.read_typetree()
        tr = next(c for c in (_target(go, *rigs._pp(x.get("component", x))) for x in gt["m_Component"])
                  if c is not None and c.type.name in ("Transform", "RectTransform"))
        names = [gt["m_Name"]]
        while rigs._pp(tr.read_typetree()["m_Father"])[1]:
            tr = _target(tr, *rigs._pp(tr.read_typetree()["m_Father"]))
            names.append(_target(tr, *rigs._pp(tr.read_typetree()["m_GameObject"])).read_typetree()["m_Name"])
        return "/".join(reversed(names[:-1]))
    except Exception:
        return None


def write_timelines(reached, d, records, bundle):
    """Her skills' TimelineAssets as timelines/<name>.json (see timeline.read): the full skill, not just its clip."""
    from . import timeline
    dirs = [o for o in reached.values() if o.type.name == "PlayableDirector"]
    n = 0
    for o in reached.values():
        if not dirs or o.type.name != "MonoBehaviour" or _cls(o) != "TimelineAsset":
            continue
        try:
            t = timeline.read(o, dirs[0], _target, _cls, _path)
        except Exception:
            continue
        os.makedirs(os.path.join(d, "timelines"), exist_ok=True)
        f = os.path.join(d, "timelines", unity.safe_name(o) + ".json")
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(t, fh, ensure_ascii=False, indent=1)
        records.append({"path": f, "bundle": unity.CAB_MAP.get(o.assets_file.name.lower(), bundle), "path_id": o.path_id, "role": "owns"})
        n += 1
    return n


def write_rig(r, records=None, bundle=""):
    """<name>.rig.json beside the layers' skeletons: what the game stacks, in draw order (finish() combines it)."""
    here = os.path.dirname(r["layers"][0]["skeleton"])
    rel = lambda f: os.path.relpath(f, here).replace(os.sep, "/")  # noqa: E731
    name, k = r["name"], 1
    while os.path.exists(os.path.join(here, name + ".rig.json")):
        k += 1; name = f"{r['name']}_{k}"
    doc = dict(r, name=name, layers=[dict(l, skeleton=rel(l["skeleton"]), atlas=[rel(a) for a in l["atlas"]]) for l in r["layers"]],
               combined=None)
    f = os.path.join(here, name + ".rig.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(rigs.dumps(doc))
    if records is not None:
        records.append({"path": f, "bundle": bundle, "path_id": 0, "role": "derived",
                        "sources": [l["skeleton"] for l in r["layers"]]})
    return f


def _link(src, dst):
    try:
        os.link(src, dst)
    except OSError:  # e.g. exFAT/FAT USB drives have no hard links
        shutil.copy2(src, dst)


def atlas_pages(base, find_texture, records=None):
    """Every .atlas under base needs its page PNGs beside it: fetch pages that live in other bundles, link ones
    exported elsewhere, and move non-page textures out of */spine/. Main process, after the exports.
    find_texture(name) -> (bundle, path_id) | None. records: list to add provenance records of new files to."""
    add = records.append if records is not None else (lambda r: None)
    fixed = missing = 0
    for a in glob.glob(os.path.join(base, "**", "*.atlas"), recursive=True):
        here = os.path.dirname(a)
        pages = PAGE.findall(open(a, encoding="utf-8", errors="replace").read())
        for pg in pages:
            dst = os.path.join(here, pg + ".png")
            if os.path.exists(dst):
                continue
            near = next((f for f in (os.path.join(here, "..", s, pg + ".png") for s in ("textures", "sprites"))
                         if os.path.exists(f)), None)
            if near:
                _link(near, dst); fixed += 1
                add({"path": dst, "bundle": "", "path_id": 0, "role": "references", "sources": [os.path.normpath(near)]})
            elif find_texture(pg):
                b, pid = find_texture(pg)
                dst = unity.save(next(o for o in unity.load(b).objects if o.path_id == pid), os.path.join(here, pg)); fixed += 1
                add({"path": dst, "bundle": b, "path_id": pid, "role": "references"})
            else:
                missing += 1
    spines = glob.glob(os.path.join(base, "**", "spine"), recursive=True)
    for sp in spines + [os.path.join(s, k) for s in spines for k in SPINE_KINDS if os.path.isdir(os.path.join(s, k))]:  # Spine data + its pages only
        pages = {p + ".png" for a in glob.glob(os.path.join(sp, "*.atlas"))
                 for p in PAGE.findall(open(a, encoding="utf-8", errors="replace").read())}
        for f in glob.glob(os.path.join(sp, "*.png")):
            if os.path.basename(f) not in pages:
                dst = os.path.join(os.path.dirname(sp if os.path.basename(sp) == "spine" else os.path.dirname(sp)), "other", "textures")
                os.makedirs(dst, exist_ok=True)
                relocate(records, f, os.path.join(dst, os.path.basename(f)))
    return fixed, missing
