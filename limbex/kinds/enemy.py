"""Enemies: appearance prefabs under Prefab/SD/Enemy and any prefab an enemy unit names (see _unit)."""
from . import _unit
from ._unit import CONTENTS, anim_source, anim_sources, contents, export_sprites, thumb_source  # noqa: F401

KIND = "enemy"
STATIC = ("enemy",)
LOC_TABLES = ("Enemies", "UnitKeyword", "AssociationName")
NAME = {"en": "Enemies", "kr": "적", "jp": "敵"}
FACETS = ("association", "trait")


def entities(static, loc, cat=None):
    return _unit.build(KIND, static.get("enemy", []), loc, cat, ("Prefab/SD/Enemy",))


def facets(e):
    return _unit.facets(e, FACETS)


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Enemies")


def plan(db, e, options):
    from ..export import ascii_name
    return _unit.plan(db, e, ascii_name(e.names.get("en", e.key)) + "_" + e.key.split("_", 1)[0], KIND)
