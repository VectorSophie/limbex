"""NPCs (and RPG-mode characters): one entity per prefab under RPGSystem/NPC and RPGSystem/Characters, named from its
folder (101005_Newbie_A -> Newbie A). Sprites, animations and particle data like an enemy's (see _unit)."""
import re

from . import Entity, Facet
from . import _unit
from ._unit import anim_source, anim_sources, contents, export_sprites  # noqa: F401

KIND = "npc"
STATIC = ("RPGSystem",)
LOC_TABLES = ()
NAME = {"en": "NPCs", "kr": "NPC", "jp": "NPC"}
FACETS = ("chapter",)
CONTENTS = _unit.CONTENTS
WHERE = re.compile(r"/RPGSystem/(NPC|Characters)/([^/]+)/(?:([^/]+)/)?([^/]+)\.prefab$")


HANGUL = re.compile("[\uac00-\ud7a3]")


def _rpg_names(game):
    """({npc / mob key: {lang: name}}, {player id: {lang: name}}) from Localize/<lang>/RPGSystem/ (rpg-loc-npc-*,
    rpg-loc-swarm-mob-*, rpg-loc-player-route-*)."""
    import json
    from .. import paths
    keys, players = {}, {}
    base = paths.localize_dir(game) if game else None
    for lang in ("en", "kr", "jp"):
        for f in sorted((base / lang / "RPGSystem").glob("*.json")) if base else []:
            to = players if "player" in f.name else keys if ("npc" in f.name or "swarm-mob" in f.name) else None
            if to is None:
                continue
            try:
                rows = json.loads(f.read_text(encoding="utf-8-sig")).get("dataList") or []
            except (ValueError, OSError):
                continue
            for x in rows:
                n = (x.get("displayName") or "").strip()
                if n and n.strip("?") and not (lang == "en" and HANGUL.search(n)):  # dev placeholders: "???", Korean in EN
                    to.setdefault(str(x.get("key")), {})[lang] = n
    return keys, players


def entities(static, loc, cat=None):
    keys, players = _rpg_names(cat.meta("game") if cat is not None else None)
    by_prefab, player_of = {}, {}  # the folder number isn't the key (BenchKid's is the Warden's): join by prefabKey
    for x in (static or {}).get("RPGSystem", []):
        pk = (x.get("prefabKey") or "").removesuffix(".prefab")
        if pk and (x.get("npcKey") or x.get("mobKey")):
            by_prefab.setdefault(pk, []).append(str(x.get("npcKey") or x.get("mobKey")))
        if pk and x.get("playerId") is not None:
            player_of.setdefault(pk, str(x["playerId"]))
    out = []
    for r in (cat.select(type="GameObject", container_glob="*/RPGSystem/*") if cat is not None else []):
        m = WHERE.search(r[4])
        if not m:
            continue
        name = re.sub(r"^\d+_", "", m[3] or m[4]).replace("_", " ")
        found = [keys[k] for k in sorted(set(by_prefab.get(r[3], []))) if k in keys]
        if not found and r[3] in player_of and player_of[r[3]] in players:
            found = [players[player_of[r[3]]]]
        names = found[0] if found and found[0].get("en") else {"en": name}
        also = sorted({f["en"] for f in found[1:] if f.get("en") and f["en"] != names["en"]})  # one prefab, several NPCs
        out.append(Entity(KIND, r[3], names, (m[2], names["en"]), {"container": r[4], "chapter": m[2], "role": m[1], "units": [],
                                                                    **({"also": also} if also else {})}))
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
