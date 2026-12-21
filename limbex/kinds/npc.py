"""NPCs (and RPG-mode characters): one entity per prefab under RPGSystem/NPC and RPGSystem/Characters, named from its
folder (101005_Newbie_A -> Newbie A). Sprites, animations and particle data like an enemy's (see _unit)."""
import os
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


INSTALL = ("Assets/Resources_moved/Localize/*/RPGSystem/*",)  # names, read directly (catalog.rebuild_entities: its inputs)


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
    out = [e for e in out if not (e.key in seen or seen.add(e.key))]
    return out + _swarm(static or {}, keys, cat)


SWARM_STATES = (("Idle", "visual"), ("Attack", "attackVisual"), ("Dead", "deadVisual"))


def _swarm(static, keys, cat):
    """RPG swarm mobs: frame animations timed entirely by data (visualKey / visualFrameCount / visualFps, and the
    attack / dead variants) over their sheet slices <visualKey>_<n> in RPGSystem/Swarm."""
    if cat is None:
        return []
    slices = {}
    for b, pid, t, n, c in cat.select(type="Sprite", container_glob="*/RPGSystem/Swarm/*"):
        slices.setdefault(n, (b, pid))
    out, seen = [], set()
    for x in static.get("RPGSystem", []):
        if not x.get("mobKey") or not x.get("visualKey") or x["mobKey"] in seen:  # the table repeats some records
            continue
        seen.add(x["mobKey"])
        states = []
        for action, f in SWARM_STATES:
            key, n, fps = x.get(f + "Key"), int(x.get(f + "FrameCount") or 0), float(x.get(f + "Fps") or 0)
            frames = [slices.get(f"{key}_{i}") for i in range(n)] if key else []
            if frames and all(frames) and fps > 0:
                states.append({"action": action, "key": key, "fps": fps, "frames": frames})
        if states:
            names = keys.get(x["mobKey"]) or {"en": x["mobKey"].replace("_", " ")}
            out.append(Entity(KIND, f"swarm/{x['mobKey']}", names, ("swarm", names.get("en", "")),
                              {"container": "", "chapter": "swarm", "role": "swarm", "units": [], "swarm": states}))
    return out


def pose_clips(db, e, d):
    """Preview clips for a swarm mob: each state's slices at its fps (data-timed); other NPCs: None (their prefab)."""
    if "swarm" not in e.data:
        return None
    from .. import unity
    os.makedirs(d, exist_ok=True)
    out, objs = [], {}
    for st in e.data["swarm"]:
        frames = []
        for i, (b, pid) in enumerate(st["frames"]):
            if b not in objs:  # each sheet bundle parsed once, not once per frame
                objs[b] = {o.path_id: o for o in unity.load(b).objects}
            sp = objs[b][pid].read()
            f = os.path.join(d, f"{st['key']}_{i}.png")
            im = sp.image  # decodes the sheet and crops: once
            if not os.path.exists(f):
                im.save(f)
            w, h = im.size
            frames.append({"file": f, "px": round(sp.m_Pivot.x * w, 1), "py": round((1 - sp.m_Pivot.y) * h, 1), "w": w, "h": h,
                           "t": round(i / st["fps"], 4)})
        out.append({"name": st["key"], "action": st["action"], "group": "idle/move" if st["action"] == "Idle" else "skills",
                    "ppu": 100, "frames": frames})
    return out


def facets(e):
    if e.data["chapter"] == "swarm":
        return [Facet("chapter", "swarm", {"en": "Swarm mobs", "kr": "군집 몹", "jp": "群れモブ"})]
    return [Facet("chapter", e.data["chapter"], {"en": e.data["chapter"]})]


def folder(e, options):
    return {"flat": "."}.get(options.layout, "NPCs")


def plan(db, e, options):
    from ..export import ascii_name
    if "swarm" in e.data:  # its sheet slices, per state
        from . import Job
        items = {}
        for st in e.data["swarm"]:
            for b, pid in st["frames"]:
                items.setdefault(b, []).append(pid)
        return [Job(b, b, os.path.getsize(b) if os.path.exists(b) else 0, "limbex.kinds.story:export_items",
                    {"bundle": b, "pids": pids, "folder": f"Swarm/{ascii_name(e.key[6:])}", "out": None, "want": None, "png": "fast"},
                    db.dep_bytes(b)) for b, pids in items.items()]
    return _unit.plan(db, e, f"{e.data['chapter']}/{ascii_name(e.key)}", KIND)


def thumb_source(db, e, variant="ut1"):
    if "swarm" in e.data:
        return tuple(e.data["swarm"][0]["frames"][0])
    return anim_source(db, e)  # the prefab's largest sprite
