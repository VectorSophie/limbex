"""Identities: one per personality entry in the game's static data."""
import functools
import os
import re

from . import ContentGroup, Entity, Facet, Job, label, season_label
from .. import identities
from ..sinners import SINNERS

KIND = "identity"
LINES = True  # its voice lines with subtitles (lines.list)
STATIC = ("personality", "season-info", "vending-machine", "skill")
LOC_TABLES = ("Personalities", "UnitKeyword", "AssociationName", "SeasonTitle", "Characters", "Skills")
NAME = {"en": "Identities", "kr": "인격", "jp": "人格"}
FACETS = ("sinner", "season", "association", "trait", "event")
SKIP_KEYWORDS = {"SMALL", "BASE_APPEARANCE"}
CONTENTS = (("poses", {"en": "Battle sprites", "kr": "전투 스프라이트", "jp": "戦闘スプライト"}, True),  # sprite-frame battle animations
            ("skill_icons", {"en": "Skill icons", "kr": "스킬 아이콘", "jp": "スキルアイコン"}, True),
            ("portraits", {"en": "Portraits", "kr": "초상", "jp": "肖像"}, True), ("fx", {"en": "Effects", "kr": "이펙트", "jp": "エフェクト"}, False),
            ("spine_sd", {"en": "SD Spine", "kr": "SD 스파인", "jp": "SD Spine"}, True),
            ("spine_art", {"en": "Illustration Spine", "kr": "일러스트 스파인", "jp": "イラストSpine"}, True),
            ("animations", {"en": "Animations", "kr": "애니메이션", "jp": "アニメーション"}, True),  # assembled, every action/variant
            ("particles", {"en": "Particle data", "kr": "파티클 데이터", "jp": "パーティクルデータ"}, False),
            ("spine_battle", {"en": "Battle animation (Spine)", "kr": "전투 애니메이션 (스파인)", "jp": "戦闘アニメーション (Spine)"}, False),  # StS2 / Godot rigs
            ("raw", {"en": "Raw game data", "kr": "원본 게임 데이터", "jp": "生のゲームデータ"}, False))  # Unity clips and timelines as JSON


APRIL_FOOLS_FROM = 400000  # 400025-400036: one per sinner, released for April Fools
APRIL_FOOLS = {"en": "April Fools", "kr": "만우절", "jp": "エイプリルフール"}


def entities(static, loc, cat=None):
    out = []
    for p in static.get("personality", []):
        i = p["id"]
        names = {lang: (loc.get(lang, {}).get("Personalities", {}).get(i) or {}).get("title") for lang in ("en", "kr", "jp")}
        names = {k: " ".join(v.split()) for k, v in names.items() if v}  # the game breaks long titles with \n
        nn = int(p.get("characterId") or str(i)[1:3])
        out.append(Entity(KIND, str(i), names or {"en": str(i)}, (nn, i), dict(
            sinner=nn, rank=p.get("rank"), season=p.get("season"),
            season_labels={lang: season_label(loc, p.get("season"), lang) for lang in ("en", "kr", "jp")},
            associations=p.get("associationList") or [], keywords=p.get("unitKeywordList") or [],
            sinner_labels={lang: v for lang in ("en", "kr", "jp") if (v := label(loc, "Characters", nn, lang))},
            labels={k: {lang: v for lang in ("en", "kr", "jp")
                        if (v := label(loc, "UnitKeyword", f"UnitKeyword_{k}", lang) or label(loc, "AssociationName", f"associationName_{k}", lang)
                            or (k if lang == "en" else None))}
                    for k in (p.get("associationList") or []) + (p.get("unitKeywordList") or [])})))
        if i >= APRIL_FOOLS_FROM:  # the game files these under season 0 (Base); grouping them apart is limbex's call
            out[-1].data.update(season="april_fools", season_labels=dict(APRIL_FOOLS),
                                inferred={"season": f"ids from {APRIL_FOOLS_FROM} are April Fools entries; the game lists season {p.get('season')}"})
    _release_seasons(out, static, loc)
    _motion_names(out, static, loc)
    return out


def _motion_names(out, static, loc):
    """motion (S1, S2...) -> the player-facing name of the skill that plays it (skill ids are <identity id>NN)."""
    by_id = {e.key: e for e in out}
    for sk in sorted(static.get("skill", []), key=lambda s: s["id"]):
        e = by_id.get(str(sk["id"] // 100))
        m = next((d.get("skillMotion") for d in sk.get("skillData") or [] if d.get("skillMotion")), None)  # later levels inherit it
        if e is None or not m or m in e.data.setdefault("motions", {}):
            continue
        names = {lang: lv[0]["name"] for lang in ("en", "kr", "jp")
                 if (lv := (loc.get(lang, {}).get("Skills", {}).get(sk["id"]) or {}).get("levelList")) and lv[0].get("name")}
        if names:
            e.data["motions"][m] = {k: v.strip('"') for k, v in names.items()}


GENERAL = {"en": "Standard", "kr": "상시", "jp": "常設"}


def _release_seasons(out, static, loc):
    """season = release season for every identity: the game tags only seasonal (1-8) and Walpurgis (91xx) ones; general
    identities say 0 and two say nothing, so their release date (updatedDate) is placed in the game's own season
    dates (season-info). general = sold by the game's general dispenser (vending machine 0)."""
    day = lambda iso: int(iso[:10].replace("-", "")) if iso else 0  # noqa: E731
    windows = sorted((day(w.get("startDate")), w["seasonId"]) for w in static.get("season-info", []))
    general = {c["id"] for m in static.get("vending-machine", []) if m.get("id") == 0
               for g in m.get("groups", []) for c in g.get("contents", []) if c.get("type") == "PERSONALITY"}
    raw = {str(p["id"]): p for p in static.get("personality", [])}
    for e in out:
        d, p = e.data, raw[e.key]
        d["general"] = int(e.key) in general
        s, date = p.get("season"), p.get("updatedDate")
        if d["season"] == "april_fools" or (isinstance(s, int) and s != 0) or not windows or not date:
            continue  # seasonal and Walpurgis: the game says which
        n = max((sid for start, sid in windows if start <= date), default=windows[0][1])
        d.update(season=n, season_labels={lang: season_label(loc, n, lang) for lang in ("en", "kr", "jp")},
                 inferred={"season": f"released {date}, inside season {n}'s dates (the game lists season {s})"})


def facets(e):
    d = e.data
    s = SINNERS[d["sinner"] - 1] if 1 <= d["sinner"] <= 12 else None
    fs = [Facet("sinner", str(d["sinner"]), {**({"en": s.name, "kr": s.speaker} if s else {"en": str(d["sinner"])}), **d.get("sinner_labels", {})}),
          Facet("season", "unlisted" if d["season"] is None else str(d["season"]), d.get("season_labels", {}))]
    # season, with general identities pulled out into their own group (the "separate general" switch groups by this)
    fs.append(Facet("season_split", "general", dict(GENERAL)) if d.get("general") else Facet("season_split", fs[1].value, fs[1].labels))
    fs += [Facet("association", a, d["labels"][a]) for a in d["associations"]]
    fs += [Facet("trait", k, d["labels"][k]) for k in d["keywords"] if k not in SKIP_KEYWORDS]
    return fs


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def _sinner(e):
    return SINNERS[e.data["sinner"] - 1]


def _prefabs(db, e):
    """Its prefab root objects. By name (indexed, ~0 ms) rather than container glob (a full scan, 0.6 s); the two agree
    for all 211 identities (checked 2026-12-15)."""
    return [r for r in db.select(type="GameObject", name_glob=f"{e.key}_*") if r[4].endswith(".prefab")]


def _rows(db, e):
    return _prefabs(db, e) + db.select(type="Sprite", name_glob=f"{e.key}[0-9][0-9]*")


APPEAR = re.compile(r"(?:^|/)(\d+)_[^_/]+_\w+?Appear\w*\.prefab$")


@functools.lru_cache(maxsize=2)
def _characters(game):
    from .. import catalog, characters
    return characters.names(catalog.load_loc(game, ["ScenarioModelCodes"]))


def plan(db, e, options):
    jobs = identities.plan(_rows(db, e), _sinner(e), only_ids={e.key})
    chars = _characters(db.meta("game")) if db.meta("game") else {}
    for j in jobs:  # identities sharing a bundle (Ishmael's 10801-10804) each take only what their own model reaches
        j["others"] = sorted({os.path.basename(r[4])[:-len(".prefab")] for r in db.select(bundle=j["bundle"])  # by bundle: its index is far narrower than type's
                              if r[2] == "GameObject" and (m := APPEAR.search(r[4])) and m[1] != j["id"]})
        j["shared"] = bool(j["others"])
        j["characters"] = chars
        j["sinners"] = {x.nn: next((n for n in chars.values() if n.get("en") == x.name), {"en": x.name}) for x in SINNERS}
        j["nn"] = _sinner(e).nn
        j["me"] = [_sinner(e).name, *_sinner(e).spellings, j["folder"].split("_", 1)[-1]]
        from .. import curated
        j["me"] += curated.load(KIND, e.key).get("also_named", [])  # asset words that are hers (10813's Cassetti clips)
    out = [Job(j["bundle"], j["bundle"], os.path.getsize(j["bundle"]) if os.path.exists(j["bundle"]) else 0,
               "limbex.identities:export_unit", {"job": j, "out": None, "want": None, "png": "fast"}, db.dep_bytes(j["bundle"]))
           for j in jobs]
    srcs = anim_sources(db, e)
    if srcs and jobs:  # assembled animation frames: built by the worker from the prefab, written only when asked for
        from .. import curated
        j0 = jobs[0]  # what partners_context returns, already in the job (calling it here would recurse into plan)
        ctx = [j0.get("characters", {}), j0.get("me", []), j0.get("sinners"), j0.get("nn")]
        b0 = srcs[0][0]
        for what, fn in (("animations", "limbex.render:export_entity"), ("particles", "limbex.particles:export_entity")):
            out.append(Job(f"{b0}#{what}", b0, os.path.getsize(b0) if os.path.exists(b0) else 0, fn,
                           {"sources": [[b, pid, None, ctx, form] for b, pid, _, form in srcs], "folder": jobs[0]["folder"], "out": None, "want": None,
                            "png": "fast", "anim": None, "labels": {"entry": curated.load(KIND, e.key), "game": e.data.get("motions")}}, db.dep_bytes(b0)))
    return out


def partners_context(db, e):
    """(characters table, her own names, sinners by number, her sinner number) for telling partners apart."""
    jobs = plan(db, e, None)
    j = jobs[0].args["job"] if jobs else {}
    return (j.get("characters", {}), j.get("me", []), j.get("sinners"), j.get("nn"))


def folder(e, options):
    from ..export import ascii_name
    s = ascii_name(_sinner(e).name)
    return {"kind": f"Identities/{s}", "flat": "."}.get(options.layout, s)


def finish(db, e, base, options, converter, records=None):
    """After the workers: Spine atlas pages from other bundles, case-only name clashes, layered rigs combined into one
    skeleton, then .skel conversion if asked. Updates `records` for renamed files. -> new file records (provenance:
    bundle/path_id for game objects, sources for files derived from other exported files)."""
    # base is the sinner folder (or the export root): post-pass only this identity's own folder(s), not its siblings
    roots = {os.path.join(base, os.path.relpath(r["path"], base).split(os.sep)[0]) for r in records or ()}
    roots = sorted(r for r in roots if os.path.isdir(r)) or [str(base)]
    new = []
    for root in roots:
        new += _finish_one(db, root, options, converter, records)
    return new


def _finish_one(db, base, options, converter, records):
    import glob as _glob
    from .. import spine
    before = set(_glob.glob(os.path.join(base, "**", "*"), recursive=True))
    new = []
    if options.shared_deps:
        def tex(name):
            r = db.select(type="Texture2D", name_glob=name)
            return r[0][:2] if r else None
        identities.atlas_pages(str(base), tex, new)
    identities.casefold_unique(str(base), (records or []) + new)
    if any(c.startswith("spine") for c in (options.contents.get("identity") or ["spine"])):
        identities.combine_rigs(str(base), new, moved=(records or []) + new)
    if options.formats != "original" and converter:
        spine.convert_tree(converter, str(base), options.spine_version)
        for sk in _glob.glob(os.path.join(base, "**", "spine", "**", "*.skel"), recursive=True):
            new.append({"path": sk, "bundle": "", "path_id": 0, "role": "converted", "sources": [sk[:-5] + ".json"]})
            if options.formats == "converted" and not options.keep_json and os.path.exists(sk[:-5] + ".json"):
                os.remove(sk[:-5] + ".json")
    new += [{"path": os.path.join(base, p["skeleton"]), "problem": p} for p in spine.check(str(base))]
    known = {os.path.normpath(r["path"]) for r in new + (records or [])}
    new += [{"path": f, "bundle": "", "path_id": 0, "role": "references"}
            for f in sorted(set(_glob.glob(os.path.join(base, "**", "*"), recursive=True)) - before)
            if os.path.isfile(f) and os.path.normpath(f) not in known]
    return new


THUMB = ("/UnitCgThumbnail/Default/{k}_{v}.", "/Unit/CG/{k}_{v}.")
ART = {"ut1": "normal", "ut3": "gacksung"}  # uptie 1 and uptie 3 ("awakening") card art; base identities have no UT3


def thumb_source(db, e, variant="ut1"):
    best, v = None, ART.get(variant, "normal")
    for b, pid, t, n, c in db.select(type="Sprite", name_glob=f"{e.key}_{v}"):
        if t == "Sprite":
            for rank, pat in enumerate(THUMB):
                if pat.format(k=e.key, v=v) in c and (best is None or rank < best[0]):
                    best = (rank, b, pid)
    if best is None and variant == "ut1":  # event entries (4000xx) have no card art, only a profile portrait
        best = next(((0, b, pid) for b, pid, t, n, c in db.select(type="Sprite", name_glob=f"{e.key}_normal_profile")
                     if t == "Sprite" and f"/Unit/Profile/Normal/{e.key}_normal_profile." in c), None)
    return best[1:] if best else None


def anim_sources(db, e):
    """[(bundle, path_id, None, form)]: the main prefab, then each alternate form (<main stem>_<Form>Appearance: Wild
    Hunt's Ride...), the same rule as the export plan. Form is None when there is only the one prefab."""
    pre = re.compile(rf"(?:^|/){e.key}_[^/]+Appear\w*\.prefab$")
    ps = sorted((os.path.basename(c)[:-len(".prefab")], b, pid) for b, pid, t, n, c in _prefabs(db, e)
                if t == "GameObject" and pre.search(c) and "/Fools_" not in c)
    if not ps:
        return []
    main = min(ps, key=lambda p: len(p[0]))
    stem = main[0][:-len("Appearance")]
    forms = [(b, pid, None, r[len(stem) + 1:].removesuffix("Appearance")) for r, b, pid in ps if r != main[0] and r.startswith(stem + "_")]
    return [(main[1], main[2], None, "base" if forms else None)] + forms


def anim_source(db, e):
    s = anim_sources(db, e)
    return s[0][:2] if s else None
