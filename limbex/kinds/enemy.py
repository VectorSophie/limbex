"""Enemies: one catalogue of every appearance prefab the regular, focused (part-based) and support unit tables name,
plus prefabs in the enemy and abnormality prefab folders no unit names (kept under their internal names). Browsed by
four separate questions the game's data mixes up (docs/game-data-notes.md#enemies): where it appears (modes overlap),
what it is, how it's fought, and its faction."""
import re

from . import Facet
from . import _unit
from ._unit import CONTENTS, anim_source, anim_sources, contents, export_sprites, thumb_source  # noqa: F401

KIND = "enemy"
STATIC = ("enemy", "abnormality-unit", "assistant", "schema-craft-enemy-set", *_unit.MODE_TABLES)
LOC_TABLES = ("Enemies", "Assist", "AbnormalityGuides", "UnitKeyword", "AssociationName")
NAME = {"en": "Enemies", "kr": "적", "jp": "敵"}
FACETS = ("mode", "class", "role", "format", "association", "risk", "sin", "trait")
MODES = {"story": ("Story", "스토리", "ストーリー"), "mirror_dungeon": ("Mirror Dungeon", "거울 던전", "鏡ダンジョン"),
         "railway": ("Refraction Railway", "거울 굴절철도", "鏡屈折鉄道"), "reflectrial": ("Reflectrial", "Reflectrial", "Reflectrial"),
         "schemacraft": ("Schemacraft", "Schemacraft", "Schemacraft"), "luxcavation": ("Luxcavation", "광산", "採光"),
         "unused": ("Not in any stage", "스테이지 없음", "ステージなし")}
CLASSES = {"abnormality": ("Abnormality / Distortion", "환상체 / 왜곡", "幻想体 / ねじれ"),
           "corrosion": ("Effloresced E.G.O", "개화 E.G.O", "開花 E.G.O"), "peccatulum": ("Peccatulum", "죄종", "大罪"),
           "human": ("Human", "인간", "人間"), "identity": ("Identity as enemy", "적 인격", "敵人格"), "shadow": ("Shadow", "그림자", "影"),
           "support": ("Support", "지원", "支援"), "mechanism": ("Mechanism unit", "기믹 유닛", "ギミックユニット"),
           "other": ("Unclassified", "미분류", "未分類")}
ROLES = {"final_boss": ("Final boss", "최종 보스", "最終ボス"), "mid_boss": ("Mid-boss", "중간 보스", "中ボス"),
         "boss": ("Boss", "보스", "ボス"), "regular": ("Regular", "일반", "通常")}
FORMATS = {"regular": ("Regular encounter", "일반 전투", "通常戦闘"), "focused": ("Focused encounter", "집중 전투", "集中戦闘"),
           "support": ("Fights alongside you", "아군 지원", "味方支援")}
HUMAN = {"FIXER", "FINGER", "CLAN", "BACK_STREET", "PEQUOD_CAPTAIN", "RICARDO", "S_CORP", "RING_FINGER_STUDENT", "RING_FINGER_DOCENT",
         "BUTLER", "DEPENDENT", "SECOND_DEPENDENT", "THIRD_DEPENDENT", "TRUST_AGENT", "BLOODFIEND", "BLACK_BEAST", "FAMILY_GA_CANDIDATE",
         "CATHERINE", "SWEEPER", "CHURCH_OF_GEARS", "MERMAID", "ON_THE_LAKE"}


def entities(static, loc, cat=None):
    units = ([dict(u, _format="regular") for u in static.get("enemy", [])] + [dict(u, _format="focused") for u in static.get("abnormality-unit", [])]
             + [dict(u, _format="support") for u in static.get("assistant", [])])
    out = _unit.build(KIND, units, loc, cat, ("Prefab/SD/Enemy", "Prefab/SD/Abnormality"))
    seen = _unit.appearances(static)
    logs = loc.get("en", {}).get("AbnormalityGuides", {})
    raw = {u["id"]: u for u in units}
    from .. import curated
    roles = curated.load_links("enemy_roles")  # namu.wiki's tiers; the game's data has no mid-boss tier
    for e in out:
        us = [raw[u["id"]] for u in e.data["units"] if u["id"] in raw]
        modes = set().union(*(seen.get(u["id"], (set(), False))[0] for u in us)) if us else set()
        e.data["modes"] = sorted(modes) or ["unused"]
        e.data["formats"] = sorted({u["_format"] for u in us})
        e.data["classes"] = sorted(_classes(e, us, seen, logs))
        rs = [roles[str(u["id"])] for u in e.data["units"] if str(u["id"]) in roles]
        tiers = {r["role"] for r in rs if r.get("role") in ROLES}
        extra = {r["role"] for r in rs if r.get("role") in ("support", "mechanism")}
        if extra:
            e.data["classes"] = sorted((set(e.data["classes"]) - {"other"}) | extra)
        if tiers or rs:
            e.data["roles"] = sorted(tiers)
            e.data["role_where"] = [w for r in rs for w in r.get("where", [])][:12]
            e.data["role_sources"] = sorted({src for r in rs for src in r.get("sources", [])})
    return out


def _classes(e, us, seen, logs):
    """What the units are, from the game's own tables, Observation Logs and keywords (several can apply)."""
    out, name = set(), " ".join(n for n in (e.names.get("en"), *e.data.get("also", [])) if n)
    kw = {k for u in us for k in u.get("unitKeywordList") or []}
    if any(u["_format"] == "support" for u in us):
        out.add("support")
    log = [logs[u["id"]] for u in us if u["id"] in logs]
    if "Peccatul" in name:
        out.add("peccatulum")
    elif log or "Effloresced" in name:
        out.add("corrosion" if "Effloresced" in name or any(re.search(r"TE", g.get("codeName") or "") for g in log) else "abnormality")
    if any(u.get("overridePersonalityId") for u in us):
        out.add("identity")
    if "SHADOW_ENEMY" in kw:
        out.add("shadow")
    listed = [seen[u["id"]] for u in us if u["id"] in seen]
    if listed and not any(shown for _, shown in listed):
        out.add("mechanism")
    if not out and (kw & HUMAN or any(u.get("associationList") for u in us) or any(u.get("isOriginNormalEnemy") for u in us)):
        out.add("human")
    return out or {"other"}


def facets(e):
    d, lab = e.data, lambda t: {"en": t[0], "kr": t[1], "jp": t[2]}  # noqa: E731
    return ([Facet("mode", m, lab(MODES[m])) for m in d.get("modes", [])] + [Facet("class", c, lab(CLASSES[c])) for c in d.get("classes", [])]
            + [Facet("role", r, lab(ROLES[r]), "curated") for r in d.get("roles", [])]
            + [Facet("format", f, lab(FORMATS[f])) for f in d.get("formats", [])] + _unit.facets(e, ("association", "risk", "sin", "trait")))


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Enemies")


def plan(db, e, options):
    from ..export import ascii_name
    return _unit.plan(db, e, ascii_name(e.names.get("en", e.key)) + "_" + e.key.split("_", 1)[0], KIND)
