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


from . import identity  # noqa: E402

REGISTRY = {m.KIND: m for m in (identity,)}


def get(kind):
    return REGISTRY[kind]
