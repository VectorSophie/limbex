"""Everything else of one sinner: E.G.O (icons, cut-in scenes), personal effects, status icons, story/CG art."""
import collections
import os
import re

from . import unity

TYPES = {"Sprite": "sprites", "Texture2D": "textures", "TextAsset": "spine", "AnimationClip": "clips"}
NOT_THEM = re.compile(r"StageNodeCG|StoryDungeonMapIllust")  # stage/dungeon art reuses the 1nnxx numbers


def _route(container, kind):
    """Where a loose asset goes, from the game's own folder path."""
    c = container.split("Resources_moved/")[-1].removeprefix("Assets/")
    if not c:
        return f"art/unpathed/{kind}"
    if c.startswith("Sprite/Unit/Profile/Ego") or c.startswith("Sprite/SkillIcon"):
        return "ego/skill_icons"
    if c.startswith("Buf/"):
        return "status_icons"
    return "art/" + os.path.dirname(c)


def plan(rows, sinner, identity_bundles):
    name, nn = sinner.alt, sinner.nn
    whole_re = re.compile(rf"(?i)SkillViewEGO_2{nn}\d{{4}}|Effect/PC/\d+_({name})/|Effect/Personality/({name})/|Sprites/SD/\d+_({name})/")
    loose_re = re.compile(rf"(?i)({name})|(^|/)(1{nn}\d\d|2{nn}\d\d)(?!\d)|(^|/)2{nn}\d{{4}}(?!\d)")
    skip = set(identity_bundles)
    whole = {}
    for b, _, t, n, c in rows:
        if b not in skip and whole_re.search(c):
            lbl = re.sub(r"\.\w+$", "", os.path.basename(c))
            whole.setdefault(b, ("effects/" if lbl.lower().startswith("fx") else "ego/cutins/") + lbl)
    sprite_names = {(b, n) for b, _, t, n, c in rows if t == "Sprite"}
    loose = collections.defaultdict(list)
    for b, pid, t, n, c in rows:
        if t not in TYPES or b in skip or b in whole or NOT_THEM.search(c):
            continue
        if t == "Texture2D" and (b, n) in sprite_names:
            continue  # the Sprite of the same name is the cropped, usable version
        if loose_re.search(n) or loose_re.search(c):
            loose[b].append((pid, _route(c, TYPES[t])))
    return list(whole.items()), list(loose.items())


def export_whole(item, out):
    """A cut-in / effect scene: export what its root object references, not the whole bundle. Bundles can be
    shared: e.g. a Canto 9 story bundle that also holds a copy of an Ishmael E.G.O cut-in (+ 40 other characters)."""
    from .identities import _reachable
    b, rel = item
    n = collections.Counter()
    env = unity.load(b)
    root_name = rel.rsplit("/", 1)[-1]
    # roots = whatever the bundle lists under that asset path (prefab GameObject, or a Timeline .playable + its clips)
    roots = [ptr.deref() for path, ptr in env.container.items()
             if os.path.splitext(os.path.basename(path))[0] == root_name]
    roots = [r for r in roots if r is not None]
    if roots:
        objs = {}
        for r in roots:
            objs.update(_reachable(r))
        objs = objs.values()
    else:
        objs = env.objects
        n["whole_bundle_fallback"] += 1
    for o in objs:
        sub = TYPES.get(o.type.name)
        if sub:
            try:
                unity.save(o, os.path.join(out, rel, sub, unity.safe_name(o))); n[rel.split("/")[0]] += 1
            except Exception:
                n["failed"] += 1
    return n


def export_loose(item, out):
    b, want = item
    want, n = dict(want), collections.Counter()
    for o in unity.load(b).objects:
        if o.path_id in want:
            try:
                unity.save(o, os.path.join(out, want[o.path_id], unity.safe_name(o))); n[want[o.path_id].split("/")[0]] += 1
            except Exception:
                n["failed"] += 1
    return n
