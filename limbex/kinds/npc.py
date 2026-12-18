"""NPCs (and RPG-mode characters): one entity per prefab under RPGSystem/NPC and RPGSystem/Characters, named from its
folder (101005_Newbie_A -> Newbie A). Sprites, animations and particle data like an enemy's (see _unit)."""
import re

from . import Entity, Facet
from . import _unit
from ._unit import anim_source, anim_sources, contents, export_sprites  # noqa: F401

KIND = "npc"
STATIC = ()
LOC_TABLES = ()
NAME = {"en": "NPCs", "kr": "NPC", "jp": "NPC"}
FACETS = ("chapter",)
CONTENTS = _unit.CONTENTS
WHERE = re.compile(r"/RPGSystem/(NPC|Characters)/([^/]+)/(?:([^/]+)/)?([^/]+)\.prefab$")


def entities(static, loc, cat=None):
    out = []
    for r in (cat.select(type="GameObject", container_glob="*/RPGSystem/*") if cat is not None else []):
        m = WHERE.search(r[4])
        if not m:
            continue
        name = re.sub(r"^\d+_", "", m[3] or m[4]).replace("_", " ")
        out.append(Entity(KIND, r[3], {"en": name}, (m[2], name), {"container": r[4], "chapter": m[2], "role": m[1], "units": []}))
    seen = set()
    return [e for e in out if not (e.key in seen or seen.add(e.key))]


def facets(e):
    return [Facet("chapter", e.data["chapter"], {"en": e.data["chapter"]})]


def folder(e, options):
    return {"flat": "."}.get(options.layout, "NPCs")


def plan(db, e, options):
    from ..export import ascii_name
    return _unit.plan(db, e, f"{e.data['chapter']}/{ascii_name(e.key)}", KIND)


def thumb_source(db, e, variant="ut1"):
    return anim_source(db, e)  # the prefab's largest sprite
