"""Enemies: one catalogue of every appearance prefab the regular, focused (part-based) and support unit tables name,
plus prefabs in the enemy and abnormality prefab folders no unit names (kept under their internal names). Browsed by
separate axes the game's data mixes up: where it appears, what it is, what it's for, its role per encounter (game),
its community tier (curated) and how it's fought (docs/enemies.md#enemy-data-model)."""
import os
import re

from . import Facet
from . import _unit
from ._unit import CONTENTS, export_sprites  # noqa: F401

KIND = "enemy"
STATIC = ("enemy", "abnormality-unit", "assistant", "abnormality-part", "skill", "schema-craft", "schema-craft-enemy-set", "part", "dungeonMap",
          "mirrordungeon-theme-floor", "railway-dungeon", "boss-raid", *_unit.MODE_TABLES)
LOC_TABLES = ("StageChapterText", "Enemies", "Assist", "AbnormalityGuides", "UnitKeyword", "AssociationName", "UnlockCode", "MirrorDungeonTheme",
              "Personalities", "Skills")
NAME = {"en": "Enemies", "kr": "적", "jp": "敵"}
FACETS = ("mode", "class", "function", "role", "tier", "format", "association", "risk", "sin", "trait", "event")
MODES = {"story": ("Story", "스토리", "ストーリー"), "mirror_dungeon": ("Mirror Dungeon", "거울 던전", "鏡ダンジョン"),
         "railway": ("Refraction Railway", "거울 굴절철도", "鏡屈折鉄道"), "reflectrial": ("Reflectrial", "Reflectrial", "Reflectrial"),
         "schemacraft": ("Schemacraft", "Schemacraft", "Schemacraft"), "luxcavation": ("Luxcavation", "광산", "採光"),
         "walpurgis": ("Walpurgis Night", "발푸르기스의 밤", "ヴァルプルギスの夜"), "event": ("Event", "이벤트", "イベント"),
         "unused": ("Not in any stage", "스테이지 없음", "ステージなし")}
CLASSES = {"abnormality": ("Abnormality / Distortion", "환상체 / 왜곡", "幻想体 / ねじれ"),
           "corrosion": ("Effloresced E.G.O", "개화 E.G.O", "開花 E.G.O"), "peccatulum": ("Peccatulum", "죄종", "大罪"),
           "human": ("Human", "인간", "人間"), "identity": ("Identity as enemy", "적 인격", "敵人格"), "shadow": ("Shadow", "그림자", "影"),
           "ordeal": ("Ordeal", "시련", "試練"), "unknown": ("Unknown", "미상", "不明")}
FUNCTIONS = {"support": ("Fights alongside you", "아군 지원", "味方支援"), "mechanism": ("Mechanism unit", "기믹 유닛", "ギミックユニット")}
ROLES = {"final_boss": ("Final boss", "최종 보스", "最終ボス"), "boss": ("Boss", "보스", "ボス"), "elite": ("Elite", "정예", "精鋭"),
         "boss_fight": ("In a boss fight", "보스전 참여", "ボス戦参加")}
TIERS = {"final_boss": ("Final boss (namu)", "최종보스 (나무위키)", "最終ボス (namu)"), "mid_boss": ("Mid-boss (namu)", "중간보스 (나무위키)", "中ボス (namu)"),
         "boss": ("Boss (namu)", "보스 (나무위키)", "ボス (namu)"), "regular": ("Regular (namu)", "일반 (나무위키)", "通常 (namu)")}
FORMATS = {"regular": ("Regular encounter", "일반 전투", "通常戦闘"), "focused": ("Focused encounter", "집중 전투", "集中戦闘")}
HUMAN = {"FIXER", "FINGER", "CLAN", "BACK_STREET", "PEQUOD_CAPTAIN", "RICARDO", "S_CORP", "RING_FINGER_STUDENT", "RING_FINGER_DOCENT",
         "BUTLER", "DEPENDENT", "SECOND_DEPENDENT", "THIRD_DEPENDENT", "TRUST_AGENT", "BLOODFIEND", "BLACK_BEAST", "FAMILY_GA_CANDIDATE",
         "CATHERINE", "SWEEPER", "CHURCH_OF_GEARS", "MERMAID", "ON_THE_LAKE"}


def entities(static, loc, cat=None):
    units = ([dict(u, _format="regular") for u in static.get("enemy", [])] + [dict(u, _format="focused") for u in static.get("abnormality-unit", [])]
             + [dict(u, _format="support") for u in static.get("assistant", [])])
    refs = {}  # Shadows: units that wear an identity (overridePersonalityId) and have no prefab of their own
    for u in units:
        if u.get("overridePersonalityId") and not u.get("appearance"):
            u["appearance"] = f"{u['overridePersonalityId']}_Shadow"
            pid = str(u["overridePersonalityId"])
            refs[u["appearance"]] = {"kind": "identity", "key": pid, "sinner": int(pid[1:3])}  # sinner: for folder(), which has no db
    out = _unit.build(KIND, units, loc, cat, ("Prefab/SD/Enemy", "Prefab/SD/Abnormality"), refs)
    from .. import curated, encounters
    enc = encounters.by_unit(static, loc)  # game data: where each unit fights, its place and role there
    claims = curated.load_links("enemy_roles")  # community (namu.wiki), one per survey row; supplementary only
    logs = loc.get("en", {}).get("AbnormalityGuides", {})
    raw = {u["id"]: u for u in units}
    for e in out:
        if e.data.get("ref"):  # every Shadow is named "(Refracted) Peccatulum Invidiae": add whose identity it wears
            title = {lang: (loc.get(lang, {}).get("Personalities", {}).get(int(e.data["ref"]["key"])) or {}).get("title") for lang in ("en", "kr", "jp")}
            e.names = {lang: f"{n} · {' '.join(title[lang].split())}" if title.get(lang) else n for lang, n in e.names.items()}
        us = [raw[u["id"]] for u in e.data["units"] if u["id"] in raw]
        es = [dict(x, unit=u["id"]) for u in us for x in enc.get(u["id"], [])]
        e.data["encounters"] = _merge(es)
        e.data["modes"] = sorted({x["mode"] for x in es}) or ["unused"]
        e.data["formats"] = sorted({x["format"] for x in es} | ({u["_format"] for u in us} - {"support"}))
        e.data["roles"] = sorted({_role(x) for x in es} - {None})
        stated = {_role(x) for x in es if x.get("basis", "game") == "game"}
        e.data["roles_inferred"] = sorted(set(e.data["roles"]) - stated)  # only from unlabelled structure (MD hard pools)
        e.data["classes"] = sorted(_classes(e, us, logs))
        fn = {"support"} if any(u["_format"] == "support" for u in us) else set()
        if es and all(x["place"] == "hidden" for x in es):
            fn.add("mechanism")  # only ever hidden in battles: a heart, a part, a hidden body
        cs = [dict(c, unit=u["id"]) for u in us for c in claims.get(str(u["id"]), [])]
        e.data["functions"] = sorted(fn)
        e.data["functions_curated"] = sorted({c["role"] for c in cs if c["role"] in FUNCTIONS} - fn)
        e.data["tiers"] = sorted({c["role"] for c in cs if c["role"] in TIERS})
        e.data["community"] = cs
    _motion_names(out, units, static, loc)
    _group(out, units, enc, static, cat)
    return out


POSE_SLOTS = ("Default", "Move", "Damaged", "Guard", "Evade", "Dead")


def _motion_names(out, units, static, loc):
    """motion slot (S1, S5...) -> the names of the skills that play it, from the units' skill patterns and the game's
    skill localization (Skills_Abnormality...). Slots aren't skill numbers: Brazen Bull's third skill plays S5; two
    skills can share one slot (S4: 'Heated Cries / Heated Screams'). data.motion_skills keeps the skill ids."""
    motion = {}
    for sk in static.get("skill", []):
        m = next((d.get("skillMotion") for d in sk.get("skillData") or [] if d.get("skillMotion")), None)
        if m:
            motion[sk["id"]] = m
    by_app = {}
    for u in units:
        ids = [c["skillID"] for p in u.get("patternList") or [] for sl in p.get("slotList") or []
               for pp in sl.get("skillParentList") or [] for c in pp.get("skillChildList") or []]
        ids += u.get("defenseSkillIDList") or []
        by_app.setdefault(u.get("appearance"), []).extend(ids)
    for e in out:
        slots = {}
        for i in dict.fromkeys(by_app.get(e.key, [])):
            if i in motion:
                slots.setdefault(motion[i], []).append(i)
        names = {}
        for m, ids in slots.items():
            per = {}
            for lang in ("en", "kr", "jp"):
                got = []
                for i in ids:
                    lv = (loc.get(lang, {}).get("Skills", {}).get(i) or {}).get("levelList") or []
                    n = lv[0].get("name", "").strip('"') if lv else ""
                    if n and n not in got:
                        got.append(n)
                if got:
                    per[lang] = " / ".join(got[:3]) + (" / …" if len(got) > 3 else "")
            if per:
                names[m] = per
        # skills performed in a non-skill pose (skillMotion Default: no attack animation of their own) don't rename it
        e.data["motions"] = {m: n for m, n in names.items() if m not in POSE_SLOTS}
        e.data["pose_skills"] = {m: n for m, n in names.items() if m in POSE_SLOTS}
        e.data["motion_skills"] = slots


UNIFY_FORM_CLIPS = True  # preview: a phase's clips become actions shared across phases (preview._anim)
FORM_RELS = ("base", "phase", "transformation", "mode_copy", "version")  # what the phase / form picker shows
RELATIONS = {"base": ("Base", "기본", "基本"), "phase": ("Phase", "페이즈", "フェーズ"), "transformation": ("Transformation", "변신", "変身"),
             "mode_copy": ("Mode copy", "모드판", "モード版"), "version": ("Version", "버전", "バージョン"), "actor": ("Fights alongside", "함께 싸움", "共闘"),
             "summon": ("Summon", "소환", "召喚"), "mechanism": ("Mechanism", "기믹", "ギミック"),
             "component": ("Linked unit", "연결 유닛", "関連ユニット")}


def _group(out, units, enc, static, cat=None):
    """Phases, forms and companions (kinds/_forms.py): phase prefabs merge into their base entry; the others stay their
    own entries, linked both ways. Also skill-only phases (one prefab through the whole phaseIDList) and body parts."""
    from . import _forms
    app_of = {u["id"]: u.get("appearance") for u in units}
    byk = {e.key: e for e in out}
    stages = {}
    for uid, rows in enc.items():
        for x in rows:
            if app_of.get(uid) in byk:
                stages.setdefault((x["mode"], x["stage"]), []).append((app_of[uid], x["place"]))
    together = {}
    for us in stages.values():
        apps = {a for a, _ in us}
        for a, place in us:
            for b in apps - {a}:
                together.setdefault((a, b), set()).add(place)
    chains = [[app_of.get(i) for i in u["phaseIDList"]] for u in units if isinstance(u.get("phaseIDList"), list) and len(u["phaseIDList"]) > 1]
    parts = {p["id"]: p for p in static.get("abnormality-part", [])}
    if cat is not None:  # prefabs' part maps can use another copy's part ids: the preview labels them from this
        import json
        cat.meta("enemy_part_types", json.dumps({str(i): p.get("partType") for i, p in parts.items()}))
    for e in out:
        mine = [c for c in chains if c and c[0] == e.key]
        e.data["skill_phases"] = max([sum(1 for a in c if a == e.key) for c in mine if len(set(c)) == 1], default=0)
        ps = {}
        for u in units:
            if u.get("appearance") == e.key:
                for pid in u.get("abnormalityPartList") or []:
                    p = parts.get(pid if isinstance(pid, int) else (pid or {}).get("partId"))
                    if p:
                        ps[p["id"]] = {"id": p["id"], "type": p.get("partType"), "destroyable": str(p.get("isDestroyable")).lower() == "true",
                                       "sprite_change": str(p.get("canChangeSpriteOnDestoryed")).lower() == "true",
                                       "vanish": str(p.get("canVanish")).lower() == "true"}
        e.data["parts"] = {e.key: sorted(ps.values(), key=lambda p: p["id"])} if len(ps) > 1 else {}
    gone, groups = set(), _forms.group([e.key for e in out if not e.data.get("ref")], together, chains)
    uses = {}  # a prefab several groups use (Mirror Dungeon Ahab's phase 2 is the regular Awaken prefab) keeps its entry
    for base, ms in groups.items():
        for m in ms:
            uses[m["appearance"]] = uses.get(m["appearance"], 0) + 1
    for base, ms in groups.items():
        be, members = byk[base], []
        for m in ms:
            me = byk[m["appearance"]]
            entry = dict(m, container=me.data["container"], names=me.names, units=[u["id"] for u in me.data["units"]], label=_label(m, ms))
            if m["relation"] == "phase" and uses[m["appearance"]] == 1 and m["appearance"] not in groups:  # the same boss: one entry
                d = be.data
                d["units"] += [u for u in me.data["units"] if u not in d["units"]]
                d["encounters"] += me.data["encounters"]
                d["also"] += [n for n in [me.names.get("en"), *me.data.get("also", [])] if n and n != be.names.get("en") and n not in d["also"]]
                d["roles_inferred"] = sorted((set(d.get("roles_inferred", [])) | set(me.data.get("roles_inferred", []))) - (set(d["roles"]) - set(d.get("roles_inferred", []))))
                for k in ("modes", "formats", "roles", "classes", "tiers"):  # not functions: a later phase waits hidden
                    d[k] = sorted((set(d.get(k, [])) | set(me.data.get(k, []))) - ({"unused"} if k == "modes" else set()))
                d["modes"] = d["modes"] or ["unused"]
                d["classes"] = [c for c in d["classes"] if c != "unknown"] or ["unknown"]  # a known phase settles it
                d["community"] += me.data["community"]
                for m, n in me.data.get("motions", {}).items():  # a later phase's skills on the same slot: both names
                    if m not in d["motions"]:
                        d["motions"][m] = n
                    elif n != d["motions"][m]:
                        d["motions"][m] = {k: " / ".join(dict.fromkeys((d["motions"][m].get(k, ""), v))).strip(" /") for k, v in n.items()}
                d["parts"].update(me.data["parts"])
                for k in ("associations", "traits"):
                    d[k] = {**me.data.get(k, {}), **d.get(k, {})}
                gone.add(me.key)
            elif m["relation"] != "base":
                me.data.setdefault("member_of", []).append({"key": base, "relation": m["relation"]})
                entry["key"] = me.key
            members.append(entry)
        be.data["members"] = members
    out[:] = [e for e in out if e.key not in gone]


FORM_WORDS = {"Awaken": ("Awaken", "각성", "覚醒"), "Erosion": ("Erosion", "침식", "侵蝕"), "Mirror": ("Mirror", "거울 던전", "鏡ダンジョン")}


def form_labels(e):
    """{picker value: {en, kr, jp}}: Phase n / 페이즈 n / フェーズ n, form words translated, and a phase's own unit name
    where it differs from the boss's (the Warden's third phase is the Chaplain)."""
    out = {}
    for m in e.data.get("members", []):
        if m["relation"] not in FORM_RELS:
            continue
        if m["relation"] in ("base", "phase"):
            head = ({"en": f"Phase {m['phase']}", "kr": f"페이즈 {m['phase']}", "jp": f"フェーズ {m['phase']}"} if m.get("phase")
                    else {"en": "Base", "kr": "기본", "jp": "基本"})
        else:
            w = m["form"].split("_")
            word = lambda t, i: FORM_WORDS.get(t, (t, t, t))[i] if not re.fullmatch(r"v\d+", t) else t  # noqa: E731
            head = {lang: word(w[0], i) + (f" ({' '.join(word(t, i) for t in w[1:])})" if len(w) > 1 else "") for i, lang in enumerate(("en", "kr", "jp"))}
        own = m.get("names") or {}
        out[m["label"]] = {lang: head[lang] + (f" · {own[lang]}" if own.get(lang) and own.get(lang) != e.names.get(lang) and m["relation"] == "phase" else "")
                           for lang in ("en", "kr", "jp")}
    return out


def _label(m, ms):
    """The picker's name for a member: Phase n, the form suffix (Awaken, Erosion, Awaken (Mirror)), or the unit's name."""
    if m["relation"] in ("base", "phase"):
        return f"Phase {m['phase']}" if m.get("phase") else "Base"
    if m["relation"] in ("transformation", "mode_copy", "version"):
        w = m["form"].split("_")
        return w[0] + (f" ({' '.join(w[1:])})" if len(w) > 1 else "")
    return (m.get("names") or {}).get("en") or m["appearance"][:-len("Appearance")]


def _role(x):
    """Game role facet value of one encounter row: the data's named boss; on the field of a boss fight that names
    nobody (story boss stages); or an elite."""
    if x["role"] == "elite" and x["place"] == "main":
        return "elite"
    if x["role"] in ("boss", "final_boss"):
        return x["role"] if x["featured"] else "boss_fight" if x["featured"] is None and x["place"] == "main" else None
    return None


def _merge(es):
    """Encounter rows grouped by (mode, context, role, place, format, featured), with their units and stages."""
    out = {}
    for x in es:
        k = (x["mode"], x["context"], x["role"], x["place"], x["format"], x["featured"], x.get("basis", "game"))
        g = out.setdefault(k, dict(zip(("mode", "context", "role", "place", "format", "featured", "basis"), k), units=[], stages=[]))
        for f, vs in (("units", [x["unit"]]), ("stages", [x["stage"]]), ("bgm", x["bgm"])):
            g.setdefault(f, [])
            g[f] += [v for v in vs if v not in g[f]]
    return list(out.values())


def _classes(e, us, logs):
    """What the units are, from the game's own tables, Observation Logs and keywords (several can apply)."""
    out, name = set(), " ".join(n for n in (e.names.get("en"), *e.data.get("also", [])) if n)
    kw = {k for u in us for k in u.get("unitKeywordList") or []}
    log = [logs[u["id"]] for u in us if u["id"] in logs]
    if not log:  # a log keyed by another copy of the same Abnormality: matched by the log's own name, exactly
        by_name = {g.get("name"): g for g in logs.values() if g.get("name")}
        # the game's own naming: Railway copies are "Refracted <name>", a unit of a part "<abnormality>::<part>"
        stems = {n.removeprefix("Refracted ").split("::")[0] for n in (e.names.get("en"), *e.data.get("also", [])) if n}
        log = [by_name[n] for n in stems if n in by_name]
    if re.search(r"(^|_)Ordeal_", e.key):  # the game's own prefab name (Ordeal_Dawn_Green...)
        out.add("ordeal")
    if "Peccatul" in name:
        out.add("peccatulum")
    elif log or "Effloresced" in name:
        out.add("corrosion" if "Effloresced" in name or any(re.search(r"TE", g.get("codeName") or "") for g in log) else "abnormality")
    if any(u.get("overridePersonalityId") for u in us):
        out.add("identity")
    if "SHADOW_ENEMY" in kw:
        out.add("shadow")
    if not out and (kw & HUMAN or any(u.get("associationList") for u in us) or any(u.get("isOriginNormalEnemy") for u in us)):
        out.add("human")
    return out or {"unknown"}  # nothing in the data says what it is


def facets(e):
    d, lab = e.data, lambda t: {"en": t[0], "kr": t[1], "jp": t[2]}  # noqa: E731
    return ([Facet("mode", m, lab(MODES[m])) for m in d.get("modes", [])] + [Facet("class", c, lab(CLASSES[c])) for c in d.get("classes", [])]
            + [Facet("function", f, lab(FUNCTIONS[f])) for f in d.get("functions", [])]
            + [Facet("function", f, lab(FUNCTIONS[f]), "curated") for f in d.get("functions_curated", [])]
            + [Facet("role", r, lab(ROLES[r]), "inferred" if r in d.get("roles_inferred", []) else "game") for r in d.get("roles", [])]
            + [Facet("tier", t, lab(TIERS[t]), "curated") for t in d.get("tiers", [])]
            + [Facet("format", f, lab(FORMATS[f])) for f in d.get("formats", [])] + _unit.facets(e, ("association", "risk", "sin", "trait")))


def _ref(db, e):
    """(module, entity) an entry borrows its model from (Shadows: their identity), or None."""
    r = e.data.get("ref")
    if not r:
        return None
    from . import get, load
    t = load(db, r["kind"], r["key"])
    return (get(r["kind"]), t) if t else None


def _delegate(name, fallback):
    """A kind hook that forwards to the referenced entity's kind, so borrowed assets are read and exported once."""
    def hook(db, e, *a, **kw):
        r = _ref(db, e)
        return getattr(r[0], name)(db, r[1], *a, **kw) if r else fallback(db, e, *a, **kw)
    hook.__name__ = name
    return hook


def contents(e, counts):
    from . import identity
    return (identity.contents if e.data.get("ref") else _unit.contents)(e, counts)


def _own_sources(db, e):
    """[(bundle, path_id, None, label)]: base, phases and forms in picker order; one prefab: the plain source."""
    ms = [m for m in e.data.get("members", []) if m["relation"] in FORM_RELS]
    if len(ms) < 2:
        return _unit.anim_sources(db, e)
    ms = sorted(ms, key=lambda m: (FORM_RELS.index(m["relation"]) > 1, m.get("phase") or 0))
    out = []
    for m in ms:
        r = next((r for r in db.select(type="GameObject", name_glob=m["appearance"]) if r[4] == m["container"]), None)
        if r:
            out.append((r[0], r[1], None, m["label"]))
    return out


anim_sources = _delegate("anim_sources", _own_sources)
anim_source = _delegate("anim_source", _unit.anim_source)
thumb_source = _delegate("thumb_source", _unit.thumb_source)


def partners_context(db, e):
    r = _ref(db, e)
    return r[0].partners_context(db, r[1]) if r and hasattr(r[0], "partners_context") else (None, (), None, None)


def folder(e, options):
    if e.data.get("ref"):  # exported where its identity goes: same files, no copy
        from . import identity
        return identity.folder(_RefEntity(e), options)
    return {"flat": "."}.get(options.layout, "Enemies")


def plan(db, e, options):
    r = _ref(db, e)
    if r:
        return r[0].plan(db, r[1], options)
    from ..export import ascii_name
    sub = ascii_name(e.names.get("en", e.key)) + "_" + e.key.split("_", 1)[0]
    jobs = _unit.plan(db, e, sub, KIND) + _parts_job(db, e, e.key, e.data.get("container"), sub)
    want = (options.contents or {}).get(KIND) if options is not None else None
    with_companions = "companions" in want if want is not None else False
    for m in e.data.get("members", []):  # the complete boss: every phase and form, companions on request
        if m["relation"] == "base" or (m["relation"] not in FORM_RELS and not with_companions):
            continue
        jobs += _unit.plan(db, _member(e, m), f"{sub}/{_member_folder(m)}", KIND)
        jobs += _parts_job(db, e, m["appearance"], m["container"], f"{sub}/{_member_folder(m)}")
    return jobs


def _parts_job(db, e, app, container, sub):
    """A parts.json beside a multipart prefab's files: its parts' types and flags, and what draws them (renderers, slots)."""
    static = (e.data.get("parts") or {}).get(app)
    r = next((r for r in db.select(type="GameObject", name_glob=app) if r[4] == container), None) if static else None
    if not r:
        return []
    from . import Job
    return [Job(f"{r[0]}#parts:{app}", r[0], 0, "limbex.kinds.enemy:export_parts",
                {"bundle": r[0], "path_id": r[1], "folder": sub, "out": None, "want": None, "parts": static, "appearance": app})]


def export_parts(bundle, path_id, folder, out, parts, appearance, want=None):
    """Worker: parts.json for one prefab: static part data (abnormality-part) joined with its part views."""
    import json
    import os
    from .. import identities, preview, unity
    root = next((o for o in unity.load(bundle).objects if o.path_id == path_id), None)
    views = {p["id"]: p for p in (preview.part_views(root, identities._reachable(root)) if root is not None else [])}
    rows = [dict(p, **{k: v for k, v in views.get(p["id"], {}).items() if k != "id"}) for p in parts]
    path = os.path.join(out, folder, "parts.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"appearance": appearance, "parts": rows}, f, ensure_ascii=False, indent=1)
    return {"files": [{"path": path, "bundle": bundle, "path_id": path_id, "role": "owns"}], "counts": {"parts": len(rows)}}


def _member(e, m):
    from . import Entity
    return Entity(KIND, m["appearance"], m.get("names") or {}, e.sort, dict(e.data, container=m["container"]))


def _member_folder(m):
    from ..export import ascii_name
    head = ascii_name(m["label"]) if m["relation"] in FORM_RELS else "companions/" + ascii_name(m["label"])
    return f"{head}_{m['appearance'].split('_', 1)[0]}"


def manifest_info(db, e):
    """What a manifest keeps beside an item's files: its members and their folders, what it belongs to, the identity it
    references, its encounters and body parts."""
    d = e.data
    return {k: v for k, v in {
        "members": [{"appearance": m["appearance"], "relation": m["relation"], "phase": m.get("phase"), "form": m.get("form"),
                     "label": m["label"], "container": m["container"], "units": m["units"], "evidence": m["evidence"],
                     "folder": None if m["relation"] == "base" else _member_folder(m), **({"key": m["key"]} if m.get("key") else {})}
                    for m in d.get("members", [])],
        "member_of": d.get("member_of"), "ref": d.get("ref"), "container": d.get("container"),
        "encounters": [{k: x[k] for k in ("mode", "context", "role", "place", "featured", "basis") if k in x} for x in d.get("encounters", [])],
        "parts": d.get("parts"), "skill_phases": d.get("skill_phases")}.items() if v}


IDENTITY_WANT = {"sprites": ["poses", "spine_sd"], "animations": ["animations"], "particles": ["particles"]}  # what a Shadow wears in battle


def want_for(e, want):
    """Enemy content choices in the referenced kind's names (Shadows: battle sprites -> poses + SD Spine)."""
    return sorted({w for c in want for w in IDENTITY_WANT.get(c, [])}) if e.data.get("ref") else want


def finish(db, e, base, options, converter, records=None):
    r = _ref(db, e)
    if r:
        return r[0].finish(db, r[1], base, options, converter, records=records) if hasattr(r[0], "finish") else []
    if not any(f"{os.sep}spine{os.sep}" in rec["path"] or "/spine/" in rec["path"] for rec in records or ()):
        return []
    from . import identity  # Spine enemies: the identity post-pass (pages from other bundles, rigs, .skel, check)
    return identity.finish(db, e, base, options, converter, records=records)


class _RefEntity:
    """Just enough of the identity entity for its folder(): key and sinner."""
    def __init__(self, e):
        self.key, self.data, self.names = e.data["ref"]["key"], {"sinner": e.data["ref"]["sinner"]}, {}
