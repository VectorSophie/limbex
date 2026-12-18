"""Abnormalities: appearance prefabs under Prefab/SD/Abnormality and any prefab an abnormality unit names (see _unit)."""
from . import _unit
from ._unit import CONTENTS, anim_source, anim_sources, contents, export_sprites, thumb_source  # noqa: F401

KIND = "abnormality"
STATIC = ("abnormality-unit",)
LOC_TABLES = ("Enemies", "UnitKeyword", "AssociationName")
NAME = {"en": "Abnormalities", "kr": "환상체", "jp": "幻想体"}
FACETS = ("risk", "sin", "trait")


def entities(static, loc, cat=None):
    return _unit.build(KIND, static.get("abnormality-unit", []), loc, cat, ("Prefab/SD/Abnormality",))


def facets(e):
    return _unit.facets(e, FACETS)


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Abnormalities")


def plan(db, e, options):
    from ..export import ascii_name
    return _unit.plan(db, e, ascii_name(e.names.get("en", e.key)) + "_" + e.key.split("_", 1)[0], KIND)
