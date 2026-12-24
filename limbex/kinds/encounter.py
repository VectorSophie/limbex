"""Encounters: one entry per stage, browsed by mode and context (Canto or Intervallo, Mirror Dungeon theme pack, Railway
line, Reflectrial raid, Schemacraft floor, Luxcavation), from the same walk of the stage data as the Enemies roles
(limbex/encounters.py; docs/game-data-notes.md#encounters-and-stages). A stage lists its waves: the battle map (a wave
without one keeps the previous), and every unit with its count, level, place and Enemies entry. Named by its stage
node where the game names one, else by its units. Previewed by its battle map's composite (Backgrounds)."""
import json
import os

from . import ContentGroup, Entity, Facet, Job
from .. import encounters
from .enemy import MODES, ROLES

KIND = "encounter"
STATIC = ("enemy", "abnormality-unit", "assistant", "schema-craft", "schema-craft-enemy-set", "part", "dungeonMap",
          "mirrordungeon-theme-floor", "railway-dungeon", "boss-raid", "battle-story", "battle-ab", "battle-dungeon",
          "battle-mirrordungeon", "battle-railway-dungeon", "battle-bossraid", "battle-exp-dungeon", "battle-thread-dungeon")
LOC_TABLES = ("StageChapterText", "UnlockCode", "MirrorDungeonTheme", "StageNode", "Enemies", "Assist")
NAME = {"en": "Encounters", "kr": "전투", "jp": "戦闘"}
FACETS = ("mode", "context", "role", "event")
AFTER = ("enemy",)  # links units to Enemies entries: built after them (a first launch builds categories one by one)
CONTENTS = (("images", {"en": "Battle map", "kr": "전투 맵", "jp": "戦闘マップ"}, True),
            ("data", {"en": "Stage data (JSON)", "kr": "스테이지 데이터 (JSON)", "jp": "ステージデータ (JSON)"}, True),
            ("units", {"en": "Enemies (complete)", "kr": "적 (전체)", "jp": "敵 (すべて)"}, False))
LANGS = ("en", "kr", "jp")
PLACES = (("unitList", "main"), ("subUnitList", "reinforcement"), ("summonList", "summon"), ("assistantUnitList", "support"),
          ("supportUnitList", "backup"))
SET_PLACES = (("enemies", "main"), ("refill", "reinforcement"), ("summons", "summon"))


def _unit_names(loc, units):
    out = {}
    for u in units:
        for lang in LANGS:
            for t in ("Enemies", "Assist"):
                e = loc.get(lang, {}).get(t, {}).get(u.get("nameID") or u["id"]) or loc.get(lang, {}).get(t, {}).get(u["id"])
                if e and e.get("name"):
                    out.setdefault(u["id"], {})[lang] = " ".join(e["name"].split())
                    break
    return out


def _waves(st, table):
    """[{map, units: [{id, count, level, place}]}] of a stage (or a Schemacraft enemy set)."""
    out, cur = [], None
    if table == "schema-craft-enemy-set":
        units = [{"id": u["unitId"], "count": u.get("count", 1), "level": None, "place": p}
                 for key, p in SET_PLACES for u in st.get(key) or [] if isinstance(u, dict) and u.get("unitId")]
        return [{"map": st.get("mapName"), "units": units}]
    for w in st.get("waveList") or []:
        cur = (w.get("battleMapInfo") or {}).get("mapName") or cur
        units = [{"id": u["unitID"], "count": u.get("unitCount", 1), "level": u.get("unitLevel"),
                  "place": "hidden" if u.get("isHide") else p} for key, p in PLACES for u in w.get(key) or []]
        out.append({"map": cur, "units": units, "bgm": w.get("bgmList") or []})
    return out


def entities(static, loc, cat=None):
    enc = encounters.by_unit(static, loc)
    tables = {t: {s["id"]: s for s in static.get(t, [])} for t in STATIC if t.startswith("battle-") or t == "schema-craft-enemy-set"}
    nodes = {}  # story stage id -> node id (titles are keyed by node)
    for p in static.get("part", []):
        for sc in p.get("subchapterList") or []:
            for n in sc.get("stageNodeList") or []:
                nodes.setdefault(n.get("stageId"), n.get("nodeId"))
    unit_of = {u["id"]: u for t in ("enemy", "abnormality-unit", "assistant") for u in static.get(t, [])}
    names = _unit_names(loc, unit_of.values())
    from . import story
    cut_of = {u: f"cutscene/{a['cutscene']}" for a in story.cutscene_appearances(static, cat).values() for u in a["units"]}
    enemy_of = {}
    for e in (cat.query("enemy", {}) if cat is not None else []):
        for u in e["data"].get("units") or []:
            enemy_of.setdefault(u["id"], e["key"])
    stages = {}
    for uid, rows in enc.items():
        for x in rows:
            k = (x["mode"], x["table"], x["stage"])
            g = stages.setdefault(k, {"contexts": [], "roles": set(), "featured": set()})
            if x["context"] not in g["contexts"]:
                g["contexts"].append(x["context"])
            if x.get("role"):
                g["roles"].add(x["role"])
            if x.get("featured"):
                g["featured"].add(uid)
    out = []
    for (mode, table, sid), g in stages.items():
        st = tables.get(table, {}).get(sid)
        if st is None:
            continue
        waves = _waves(st, table)
        for w in waves:
            for u in w["units"]:
                u["name"] = names.get(u["id"], {})
                if u["id"] in enemy_of:
                    u["enemy"] = enemy_of[u["id"]]
                elif u["id"] in cut_of:  # no battle prefab left; its appearance survives in a cutscene
                    u["cutscene"] = cut_of[u["id"]]
        title = {}
        node = nodes.get(sid) if table in ("battle-story", "battle-ab") else None
        for lang in LANGS:
            t = (loc.get(lang, {}).get("StageNode", {}).get(node) or {}).get("title") if node else None
            if t:
                title[lang] = " ".join(t.split())
        if not title:  # no node title: the stage's featured (else main) units
            main = [u for w in waves for u in w["units"] if u["place"] == "main"]
            lead = [u for u in main if u["id"] in g["featured"]] or main
            seen = []
            for u in lead:
                if u["id"] not in [s["id"] for s in seen]:
                    seen.append(u)
            for lang in LANGS:
                ns = [u["name"].get(lang) or u["name"].get("en") for u in seen if u["name"]]
                ns = list(dict.fromkeys(n for n in ns if n))
                if ns:
                    title[lang] = ", ".join(ns[:2]) + (f" +{len(ns) - 2}" if len(ns) > 2 else "")
        role = next((r for r in ("final_boss", "boss", "elite") if r in g["roles"]), None)
        out.append(Entity(KIND, f"{mode}/{table}/{sid}", title or {"en": f"Stage {sid}"},
                          (list(MODES).index(mode) if mode in MODES else 99, g["contexts"][0], str(sid)),
                          {"mode": mode, "table": table, "stage": sid, "context": g["contexts"][0], "contexts": g["contexts"],
                           "role": role, "waves": waves, "map": next((w["map"] for w in waves if w["map"]), None),
                           "level": st.get("stageLevel") or st.get("recommendedLevel"), "stage_type": st.get("stageType"),
                           "turn_limit": st.get("turnLimit"), "story": st.get("story")}))
    return out


def facets(e):
    d, lab = e.data, lambda t: dict(zip(LANGS, t))  # noqa: E731
    fs = [Facet("mode", d["mode"], lab(MODES[d["mode"]]))] if d["mode"] in MODES else []
    fs += [Facet("context", c, {"en": c}) for c in d["contexts"]]
    if d.get("role") in ROLES:
        fs.append(Facet("role", d["role"], lab(ROLES[d["role"]])))
    return fs


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Encounters")


def _map_entity(db, e):
    from . import load
    return load(db, "background", f"battle/{e.data['map']}") if e.data.get("map") else None


def thumb_source(db, e, variant="ut1"):
    from . import background
    m = _map_entity(db, e)
    return background.thumb_source(db, m) if m else None


def anim_source(db, e):
    return None


def _refs(db, e, want):
    out = []
    if "images" in want and e.data.get("map") and _map_entity(db, e):
        out.append(("background", f"battle/{e.data['map']}"))
    if "units" in want:
        for u in (u for w in e.data["waves"] for u in w["units"] if u.get("enemy")):
            if ("enemy", u["enemy"]) not in out:
                out.append(("enemy", u["enemy"]))
    return out


def expand(db, e, want):
    """Exported with the stage, each once however many selected stages share it, in its own category's folder: the
    battle map (Backgrounds) and, with "Enemies (complete)", every unit's Enemies entry."""
    return _refs(db, e, want)


def plan(db, e, options):
    from ..export import ascii_name
    sub = f"{ascii_name(e.data['mode'])}/{ascii_name(e.data['context'])}/{ascii_name(e.names.get('en', ''))}_{e.data['stage']}"
    want = options.contents.get(KIND, [c[0] for c in CONTENTS if c[2]])
    refs = [{"kind": k, "key": key} for k, key in _refs(db, e, want)]  # their files: the manifest's items of those keys
    return [Job(f"{e.key}#data", "", 0, "limbex.kinds.encounter:export_stage",
                {"data": {"key": e.key, "names": e.names, **e.data, "exported_with": refs}, "folder": sub, "out": None, "want": None})]


def export_stage(data, folder, out, want=None):
    """Worker: encounter.json (mode, context, waves with units and their Enemies entries, map, level)."""
    if want is not None and "data" not in want:
        return {"files": [], "counts": {}}
    f = os.path.join(out, folder, "encounter.json")
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    return {"files": [{"path": f, "bundle": "", "path_id": 0, "role": "derived"}], "counts": {"data": 1}}
