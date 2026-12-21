"""E.G.O: one per entry in the game's static data (ego). Art comes in two states: awakening and corrosion."""
import os

from . import ContentGroup, Entity, Facet, Job, label, season_label
from .. import unity
from ..sinners import SINNERS

KIND = "ego"
STATIC = ("ego", "season-info", "skill")
LOC_TABLES = ("Egos", "SeasonTitle", "Characters")
NAME = {"en": "E.G.O", "kr": "E.G.O", "jp": "E.G.O"}
FACETS = ("sinner", "season", "risk", "abnormality", "event")
RISK = ("ZAYIN", "TETH", "HE", "WAW", "ALEPH")
CONTENTS = (("art", {"en": "Art", "kr": "아트", "jp": "アート"}, True),
            ("icons", {"en": "Skill icons", "kr": "스킬 아이콘", "jp": "スキルアイコン"}, True),
            ("animations", {"en": "Animations", "kr": "애니메이션", "jp": "アニメーション"}, False),
            ("particles", {"en": "Particle data", "kr": "파티클 데이터", "jp": "パーティクルデータ"}, False))  # raw systems, materials, textures, timing: not drawn yet
ART = {"ut1": "cg", "ut3": "e_cg"}  # card art: awakening / corrosion (the UI's two-state art switch)


def _day(iso):
    return int(iso[:10].replace("-", "")) if iso else 0


def entities(static, loc, cat=None):
    windows = sorted((_day(w.get("startDate")), w["seasonId"]) for w in static.get("season-info", []))
    script = {}  # skill -> the view it plays (skillData actionScript; early E.G.O point one view over)
    for sk in static.get("skill", []):
        a = next((d.get("actionScript") for d in sk.get("skillData") or [] if d.get("actionScript")), None)
        if a and str(a).isdigit():
            script[sk["id"]] = int(a)
    out = []
    for p in static.get("ego", []):
        i, nn, date = p["id"], int(p.get("characterId") or str(p["id"])[1:3]), p.get("updatedDate")
        names = {lang: (loc.get(lang, {}).get("Egos", {}).get(i) or {}).get("name") for lang in ("en", "kr", "jp")}
        names = {k: " ".join(v.split()) for k, v in names.items() if v}
        s, inferred = p.get("season"), {}
        if s in (0, None) and windows and date:  # the game tags standard E.G.O 0: place them by release date
            n = max((sid for start, sid in windows if start <= date), default=windows[0][1])
            inferred["season"] = f"released {date}, inside season {n}'s dates (the game lists season {s})"
            s = n
        risk = p.get("egoType") or ""
        data = dict(sinner=nn, risk=risk, season=s, awaken_skill=p.get("awakeningSkillId"), corrosion_skill=p.get("corrosionSkillId"),
                    season_labels={lang: season_label(loc, s, lang) for lang in ("en", "kr", "jp")},
                    sinner_labels={lang: v for lang in ("en", "kr", "jp") if (v := label(loc, "Characters", nn, lang))})
        if inferred:
            data["inferred"] = inferred
        data["views"] = [{"action": a, "skill": sk, "view": script.get(sk) or sk}
                         for a, sk in (("Awakening", p.get("awakeningSkillId")), ("Corrosion", p.get("corrosionSkillId"))) if sk]
        out.append(Entity(KIND, str(i), names or {"en": str(i)}, (nn, RISK.index(risk) if risk in RISK else 9, i), data))
    from .. import curated
    links = curated.load_links("ego_abnormality")  # curated from the game's own abName (base E.G.O: none)
    for e in out:
        if e.key in links:
            e.data["abnormality"] = links[e.key]["abnormality"]
    by_id = {e.key: e for e in out}
    for e in list(out):  # battle-cinematic entries (201011...): stripped variants playing their parent's view
        parent = by_id.get(e.key[:-1]) if len(e.key) == 6 else None
        if parent is not None:
            parent.data.setdefault("cinematic", []).append({"id": int(e.key), "names": e.names, "views": e.data["views"]})
            out.remove(e)
    return out


def facets(e):
    d = e.data
    s = SINNERS[d["sinner"] - 1] if 1 <= d["sinner"] <= 12 else None
    return [Facet("sinner", str(d["sinner"]), {**({"en": s.name, "kr": s.speaker} if s else {"en": str(d["sinner"])}), **d.get("sinner_labels", {})}),
            Facet("season", "unlisted" if d["season"] is None else str(d["season"]), d.get("season_labels", {})),
            Facet("risk", d["risk"], {lang: d["risk"] for lang in ("en", "kr", "jp")})] + (
        [Facet("abnormality", d["abnormality"].get("en", ""), d["abnormality"], "curated")] if d.get("abnormality") else [])


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def _sinner(e):
    return SINNERS[e.data["sinner"] - 1]


def folder(e, options):
    from ..export import ascii_name
    s = ascii_name(_sinner(e).name)
    return {"kind": f"E.G.O/{s}", "flat": "."}.get(options.layout, s)


def _sub(name, key):
    """Where an E.G.O sprite goes: art/awaken, art/corrosion, art (banners), from the game's own names."""
    rest = name[len(key) + 1:]
    if rest == "e_cg" or rest.startswith("erosion"):
        return "art/corrosion"
    if rest == "cg" or rest.startswith("awaken"):
        return "art/awaken"
    return "art"


def plan(db, e, options):
    from ..export import ascii_name
    items = {}  # bundle -> [[path_id, sub]]
    for b, pid, t, n, c in db.select(type="Sprite", name_glob=f"{e.key}_*"):
        if "/Unit/" in c and n.startswith(f"{e.key}_"):
            items.setdefault(b, []).append([pid, _sub(n, e.key)])
    for sk in (e.data.get("awaken_skill"), e.data.get("corrosion_skill")):
        for b, pid, t, n, c in db.select(type="Sprite", name_glob=f"{sk}*") if sk else []:
            if "/SkillIcon/" in c:
                items.setdefault(b, []).append([pid, "icons"])
    sub = f"E.G.O/{e.key}_{ascii_name(e.names.get('en', e.key))}"
    srcs = anim_sources(db, e)
    extra = []
    if srcs:
        from .. import curated
        for what, fn in (("animations", "limbex.render:export_entity"), ("particles", "limbex.particles:export_entity")):
            extra.append(Job(f"{srcs[0][0]}#{what}", srcs[0][0], os.path.getsize(srcs[0][0]) if os.path.exists(srcs[0][0]) else 0,
                             fn, {"sources": [[b, pid, a, None] for b, pid, a, _ in srcs], "folder": sub, "out": None,
                                  "want": None, "png": "fast", "anim": None, "labels": {"entry": curated.load(KIND, e.key)}}, db.dep_bytes(srcs[0][0])))
    return extra + [Job(b, b, os.path.getsize(b) if os.path.exists(b) else 0, "limbex.kinds.ego:export_items",
                {"bundle": b, "items": its, "folder": sub, "out": None, "want": None, "png": "fast"}, db.dep_bytes(b))
            for b, its in items.items()]


def export_items(bundle, items, folder, out, want=None, png="fast"):
    """Worker: save the listed objects of one bundle under out/folder/<sub>/. -> {"files", "counts"}."""
    unity.PNG_LEVEL = unity.PNG_LEVELS[png]
    where = {pid: sub for pid, sub in items}
    files, counts = [], {}
    for o in unity.load(bundle).objects:
        sub = where.get(o.path_id)
        if sub is None or want is not None and sub.split("/")[0] not in want:
            continue
        f = unity.save(o, os.path.join(out, folder, sub, unity.safe_name(o)))
        files.append({"path": f, "bundle": unity.CAB_MAP.get(o.assets_file.name.lower(), bundle), "path_id": o.path_id, "role": "owns"})
        counts[sub.split("/")[0]] = counts.get(sub.split("/")[0], 0) + 1
    return {"files": files, "counts": counts}


def thumb_source(db, e, variant="ut1"):
    for b, pid, t, n, c in db.select(type="Sprite", name_glob=f"{e.key}_{ART.get(variant, 'cg')}"):
        if t == "Sprite" and "/Unit/EgoCG/" in c:
            return b, pid
    return None


def anim_source(db, e):
    return None


def anim_sources(db, e):
    """[(bundle, path_id, action)]: each skill's SkillViewEGO prefab, then the corroded unit's ErosionAppearance."""
    out = []
    for v in e.data.get("views") or []:
        r = next((r for r in db.select(type="GameObject", name_glob=f"SkillViewEGO_{v['view']}") if "SkillViewEGO_" in r[4]), None)
        if r:
            out.append((r[0], r[1], v["action"], None))
    cs = e.data.get("corrosion_skill")
    r = next((r for r in db.select(type="GameObject", name_glob=f"*ErosionAppearance*{cs}*") if r[4].endswith(".prefab")), None) if cs else None
    if r:
        out.append((r[0], r[1], "Corroded", None))
    return out
