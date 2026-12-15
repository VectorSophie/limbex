"""Category registry. Each kind module exposes the same interface (see identity.py); the backend and frontend
handle every kind the same way, so adding E.G.O / enemies / … is a new module here, not a rewrite."""
import re
from dataclasses import dataclass, field


@dataclass
class Entity:
    kind: str
    key: str
    names: dict            # {"en": ..., "kr": ..., "jp": ...}
    sort: tuple = ()
    data: dict = field(default_factory=dict)


@dataclass
class Facet:
    facet: str             # "sinner", "season", "association", "trait", ...
    value: str
    labels: dict           # {"en": ..., "kr": ...}
    source: str = "game"   # "game" (static data / localize) or "curated" (our own tables)


@dataclass
class ContentGroup:
    name: str
    label: dict
    count: int
    default: bool = True


@dataclass
class Job:
    unit: str              # work is grouped per unit (a bundle), so each bundle is decoded once
    bundle: str
    bundle_bytes: int
    fn: str                # "module:function" worker entry point
    args: dict


def plain(text):
    """Unity rich text -> (plain text, retired?). <s> marks keywords the game has retired."""
    t = text or ""
    return re.sub(r"<[^>]*>", "", t), "<s>" in t


def label(loc, table, key, lang):
    e = loc.get(lang, {}).get(table, {}).get(key) or {}
    s, retired = plain(e.get("content") or e.get("name") or e.get("title"))
    return (s + " (legacy)" if retired else s) if s else None


def season_label(loc, season, lang):
    """The game's own season names: SeasonTitle season_title_N (e.g. 1 = ORIENTATION)."""
    kr = lang == "kr"
    if season is None:
        return "미분류" if kr else "Unlisted"
    if season == 0:
        return "기본" if kr else "Base"
    if season == 8000:
        return "콜라보" if kr else "Collaboration"
    if season > 9100:
        return f"발푸르기스 {season - 9100}" if kr else f"Walpurgis Night {season - 9100}"
    t = label(loc, "SeasonTitle", f"season_title_{season}", lang)
    return f"{'시즌' if kr else 'Season'} {season}" + (f" · {t}" if t else "")


from . import identity  # noqa: E402

REGISTRY = {m.KIND: m for m in (identity,)}


def get(kind):
    return REGISTRY[kind]


def load(cat, kind, key):
    """Entity from the catalog, or None."""
    r = cat.entity(kind, key)
    return Entity(r["kind"], r["key"], r["names"], tuple(r["sort"]), r["data"]) if r else None
