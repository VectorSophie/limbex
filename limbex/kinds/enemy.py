"""Enemies: one catalogue of every appearance prefab the regular, focused (part-based) and support unit tables name,
plus prefabs in the enemy and abnormality prefab folders no unit names (kept under their internal names). Browsed by
separate axes the game's data mixes up: where it appears, what it is, what it's for, its role per encounter (game),
its community tier (curated) and how it's fought (docs/game-data-notes.md#enemy-data-model)."""
import re

from . import Facet
from . import _unit
from ._unit import CONTENTS, export_sprites  # noqa: F401

KIND = "enemy"
STATIC = ("enemy", "abnormality-unit", "assistant", "schema-craft", "schema-craft-enemy-set", "part", "dungeonMap",
          "mirrordungeon-theme-floor", "railway-dungeon", "boss-raid", *_unit.MODE_TABLES)
LOC_TABLES = ("Enemies", "Assist", "AbnormalityGuides", "UnitKeyword", "AssociationName", "UnlockCode", "MirrorDungeonTheme",
              "Personalities")
NAME = {"en": "Enemies", "kr": "적", "jp": "敵"}
FACETS = ("mode", "class", "function", "role", "tier", "format", "association", "risk", "sin", "trait")
MODES = {"story": ("Story", "스토리", "ストーリー"), "mirror_dungeon": ("Mirror Dungeon", "거울 던전", "鏡ダンジョン"),
         "railway": ("Refraction Railway", "거울 굴절철도", "鏡屈折鉄道"), "reflectrial": ("Reflectrial", "Reflectrial", "Reflectrial"),
         "schemacraft": ("Schemacraft", "Schemacraft", "Schemacraft"), "luxcavation": ("Luxcavation", "광산", "採光"),
         "walpurgis": ("Walpurgis Night", "발푸르기스의 밤", "ヴァルプルギスの夜"), "event": ("Event", "이벤트", "イベント"),
         "unused": ("Not in any stage", "스테이지 없음", "ステージなし")}
CLASSES = {"abnormality": ("Abnormality / Distortion", "환상체 / 왜곡", "幻想体 / ねじれ"),
           "corrosion": ("Effloresced E.G.O", "개화 E.G.O", "開花 E.G.O"), "peccatulum": ("Peccatulum", "죄종", "大罪"),
           "human": ("Human", "인간", "人間"), "identity": ("Identity as enemy", "적 인격", "敵人格"), "shadow": ("Shadow", "그림자", "影"),
           "other": ("Unclassified", "미분류", "未分類")}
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
        e.data["classes"] = sorted(_classes(e, us, logs))
        fn = {"support"} if any(u["_format"] == "support" for u in us) else set()
        if es and all(x["place"] == "hidden" for x in es):
            fn.add("mechanism")  # only ever hidden in battles: a heart, a part, a hidden body
        cs = [dict(c, unit=u["id"]) for u in us for c in claims.get(str(u["id"]), [])]
        e.data["functions"] = sorted(fn)
        e.data["functions_curated"] = sorted({c["role"] for c in cs if c["role"] in FUNCTIONS} - fn)
        e.data["tiers"] = sorted({c["role"] for c in cs if c["role"] in TIERS})
        e.data["community"] = cs
    return out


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
        k = (x["mode"], x["context"], x["role"], x["place"], x["format"], x["featured"])
        g = out.setdefault(k, dict(zip(("mode", "context", "role", "place", "format", "featured"), k), units=[], stages=[]))
        for f, vs in (("units", [x["unit"]]), ("stages", [x["stage"]]), ("bgm", x["bgm"])):
            g.setdefault(f, [])
            g[f] += [v for v in vs if v not in g[f]]
    return list(out.values())


def _classes(e, us, logs):
    """What the units are, from the game's own tables, Observation Logs and keywords (several can apply)."""
    out, name = set(), " ".join(n for n in (e.names.get("en"), *e.data.get("also", [])) if n)
    kw = {k for u in us for k in u.get("unitKeywordList") or []}
    log = [logs[u["id"]] for u in us if u["id"] in logs]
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
    return out or {"other"}


def facets(e):
    d, lab = e.data, lambda t: {"en": t[0], "kr": t[1], "jp": t[2]}  # noqa: E731
    return ([Facet("mode", m, lab(MODES[m])) for m in d.get("modes", [])] + [Facet("class", c, lab(CLASSES[c])) for c in d.get("classes", [])]
            + [Facet("function", f, lab(FUNCTIONS[f])) for f in d.get("functions", [])]
            + [Facet("function", f, lab(FUNCTIONS[f]), "curated") for f in d.get("functions_curated", [])]
            + [Facet("role", r, lab(ROLES[r])) for r in d.get("roles", [])]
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


anim_sources = _delegate("anim_sources", _unit.anim_sources)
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
    return _unit.plan(db, e, ascii_name(e.names.get("en", e.key)) + "_" + e.key.split("_", 1)[0], KIND)


def finish(db, e, base, options, converter, records=None):
    r = _ref(db, e)
    return r[0].finish(db, r[1], base, options, converter, records=records) if r and hasattr(r[0], "finish") else []


class _RefEntity:
    """Just enough of the identity entity for its folder(): key and sinner."""
    def __init__(self, e):
        self.key, self.data, self.names = e.data["ref"]["key"], {"sinner": e.data["ref"]["sinner"]}, {}
