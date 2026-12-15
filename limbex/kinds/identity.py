"""Identities: one per personality entry in the game's static data."""
import os
import re

from . import ContentGroup, Entity, Facet, Job, label
from .. import identities
from ..sinners import SINNERS

KIND = "identity"
NAME = {"en": "Identities", "kr": "인격"}
FACETS = ("sinner", "season", "association", "trait")
SKIP_KEYWORDS = {"SMALL", "BASE_APPEARANCE"}
CONTENTS = (("poses", {"en": "Poses", "kr": "포즈"}, True), ("skill_icons", {"en": "Skill icons", "kr": "스킬 아이콘"}, True),
            ("portraits", {"en": "Portraits", "kr": "초상"}, True), ("fx", {"en": "Effects", "kr": "이펙트"}, False),
            ("spine", {"en": "Spine", "kr": "스파인"}, True))


def entities(static, loc):
    out = []
    for p in static.get("personality", []):
        i = p["id"]
        names = {lang: (loc.get(lang, {}).get("Personalities", {}).get(i) or {}).get("title") for lang in ("en", "kr", "jp")}
        names = {k: v for k, v in names.items() if v}
        nn = int(p.get("characterId") or str(i)[1:3])
        out.append(Entity(KIND, str(i), names or {"en": str(i)}, (nn, i), dict(
            sinner=nn, rank=p.get("rank"), season=p.get("season"),
            associations=p.get("associationList") or [], keywords=p.get("unitKeywordList") or [],
            labels={k: {lang: label(loc, "UnitKeyword", f"UnitKeyword_{k}", lang) or label(loc, "AssociationName", f"associationName_{k}", lang) or k
                        for lang in ("en", "kr")}
                    for k in (p.get("associationList") or []) + (p.get("unitKeywordList") or [])})))
    return out


def facets(e):
    d = e.data
    s = SINNERS[d["sinner"] - 1] if 1 <= d["sinner"] <= 12 else None
    fs = [Facet("sinner", str(d["sinner"]), {"en": s.name, "kr": s.speaker} if s else {"en": str(d["sinner"])}),
          Facet("season", "unlisted" if d["season"] is None else str(d["season"]), {})]
    fs += [Facet("association", a, d["labels"][a]) for a in d["associations"]]
    fs += [Facet("trait", k, d["labels"][k]) for k in d["keywords"] if k not in SKIP_KEYWORDS]
    return fs


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def _sinner(e):
    return SINNERS[e.data["sinner"] - 1]


def plan(rows, e, options):
    jobs = identities.plan(rows, _sinner(e), only_ids={e.key})
    return [Job(j["bundle"], j["bundle"], os.path.getsize(j["bundle"]) if os.path.exists(j["bundle"]) else 0,
                "limbex.identities:export_one", {"job": j}) for j in jobs]


THUMB = ("/UnitCgThumbnail/Default/{k}_normal.", "/Unit/CG/{k}_normal.")


def thumb_source(rows, e):
    best = None
    for b, pid, t, n, c in rows:
        if t == "Sprite":
            for rank, pat in enumerate(THUMB):
                if pat.format(k=e.key) in c and (best is None or rank < best[0]):
                    best = (rank, b, pid)
    return best[1:] if best else None


def anim_source(rows, e):
    pre = re.compile(rf"(?:^|/){e.key}_[^/]+Appear\w*\.prefab$")
    for b, pid, t, n, c in rows:
        if t == "GameObject" and pre.search(c) and "/Fools_" not in c:
            return b, pid
    return None
