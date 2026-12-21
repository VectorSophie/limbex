"""Story dialogue, discovered from the dialogue files themselves (Localize/<lang>/StoryData/<LANG>_<story>.json), not
from whatever art or audio survives: a retired event keeps its text after its illustrations and voices are gone.

Where a story belongs, in order of evidence:
  theater   storytheater-main / -other list it under a subchapter, in order, with its stage node and Before / After
  identity  storytheater-personality lists it under an identity
  stage     a stage's `story` (enter / exit / others) names it: the stage's subchapter (how the Arknights collaboration's
            stories are still reachable after its theater entries were removed)
  family    nothing names it, but stories of its id family (the id without its node number: PC02B -> PC) are placed:
            inferred, marked so
  (none)    unplaced, still listed
"""
import re
from collections import Counter

FAMILY = re.compile(r"^(.*?)(\d{2})([A-Za-z]+\d*)$")


def family(story):
    m = FAMILY.match(story)
    return m[1] if m else story


def _stage_refs(static):
    """{story id: stage id} from every battle table's story field (strings or {"storyID": ...} entries)."""
    out = {}
    for t, rows in static.items():
        if not t.startswith("battle-"):
            continue
        for s in rows:
            for v in (s.get("story") or {}).values():
                for x in v if isinstance(v, list) else [v]:
                    sid = x.get("storyID") or x.get("storyId") if isinstance(x, dict) else x
                    if isinstance(sid, str):
                        out.setdefault(sid, s.get("id"))
    return out


def place(story_ids, static, chapters, stage_sub, identity_names):
    """[{story, group, episode, subchapter, order, node, detail, basis}] for every story id given.
    chapters: {subchapter: (mode, name)} (encounters.chapters); stage_sub: {stage id: subchapter};
    identity_names: {personality id: {lang: name}}."""
    placed = {}
    n = 0
    for t in ("storytheater-main", "storytheater-other"):
        for g in static.get(t, []):
            sub = g.get("subChapterId")
            mode, name = chapters.get(sub, ("event" if g.get("chapterId") == 91 else "story", f"Chapter {sub}"))
            for s in sorted(g.get("storyList") or [], key=lambda s: s.get("id", 0)):
                if "storyId" not in s:
                    continue
                n += 1
                placed.setdefault(s["storyId"], {"group": mode, "episode": name, "subchapter": sub, "order": n, "node": s.get("nodeId"),
                                                 "detail": s.get("stageDetail"), "basis": "theater"})
    for c in static.get("storytheater-personality", []):
        for p in c.get("storyList") or []:
            for s in p.get("personalityStoryList") or []:
                n += 1
                nm = (identity_names.get(p["personalityId"]) or {}).get("en") or str(p["personalityId"])
                placed.setdefault(s["storyId"], {"group": "identity", "episode": nm, "subchapter": None, "order": n,
                                                 "node": None, "detail": None, "basis": "identity", "identity": p["personalityId"]})
    refs = _stage_refs(static)
    for sid in sorted(story_ids):
        if sid not in placed and sid in refs and stage_sub.get(refs[sid]) in chapters:
            sub = stage_sub[refs[sid]]
            mode, name = chapters[sub]
            n += 1
            placed[sid] = {"group": mode, "episode": name, "subchapter": sub, "order": n, "node": refs[sid], "detail": None, "basis": "stage"}
    fam = {}
    for sid, d in placed.items():
        if d["subchapter"] is not None:
            fam.setdefault(family(sid), Counter())[d["subchapter"]] += 1
    out = []
    for sid in sorted(story_ids):
        d = placed.get(sid)
        if d is None and family(sid) in fam:
            sub = fam[family(sid)].most_common(1)[0][0]
            mode, name = chapters.get(sub, ("event", f"Chapter {sub}"))
            n += 1
            d = {"group": mode, "episode": name, "subchapter": sub, "order": n, "node": None, "detail": None, "basis": "family"}
        if d is None:
            n += 1
            d = {"group": "unplaced", "episode": None, "subchapter": None, "order": n, "node": None, "detail": None, "basis": None}
        out.append(dict(d, story=sid))
    return out
