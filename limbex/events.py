"""Events, from how the game ships its data: a content release adds static-data files named after it
(static-data/enemy/enemy-pilgrimage.json, battle-story/battle-story-a1c6p1.json). Every row keeps the code of the file
it came from, so content can be grouped by the release that added it: an event, a Walpurgis Night, a Canto part,
Schemacraft. Bare numbers in file names only split a table across files; they aren't events.

This groups; it doesn't say whether an event is over. The game removes the switch (the event / main-event rows)
but keeps the content, and nothing in the data marks an event ended (docs/game-data-notes.md).
"""
import re

WALPURGIS = re.compile(r"^(?:walpu|wp)(\d+)$", re.I)
QUALIFIERS = {"hard", "normal", "easy", "extreme", "re", "unit", "event", "list", "data", "story", "battle", "new", "old"}


def _tokens(base):
    return [t for t in re.split(r"[-_]", base) if t]


def release_tokens(files):
    """Release codes from static-data file names [(folder, base name)]: a token found in the files of at least three
    different tables, that isn't itself a table word (enemy, story...), a number or a qualifier (hard, normal, re). A
    token one table alone uses (mirrordungeon-battle5-0) only splits that table."""
    words = {w.lower() for f, _ in files for w in _tokens(f)}
    seen = {}
    for folder, base in files:
        for t in _tokens(base):
            seen.setdefault(t, set()).add(folder)
    return {t for t, fs in seen.items() if len(fs) >= 3 and not t.isdigit() and t.lower() not in words and t.lower() not in QUALIFIERS}


def code(folder, base, tokens):
    """The release code of a static-data file: the first release token in its name, or None."""
    return next((t for t in _tokens(base) if t in tokens), None)


def names(static, sources, chapters, stage_sub):
    """{code: name}: the subchapters of the stages a code's battle files define (encounters.chapters names them).
    sources: {id(row): code}. (Not the part table: every part row sits in its newest file.)"""
    subs = {}
    for t, rows in static.items():
        if t.startswith("battle-"):
            for s in rows:
                c = sources.get(id(s))
                if c and s.get("id") in stage_sub:
                    subs.setdefault(c, [])
                    if stage_sub[s["id"]] not in subs[c]:
                        subs[c].append(stage_sub[s["id"]])
    out = {}
    generic = re.compile(r"^(?:Intervallo [\d.]+|Chapter \S+)$")
    for c, ids in subs.items():
        ns = list(dict.fromkeys(chapters[i][1] for i in ids if i in chapters))
        ns = [n for n in ns if not generic.match(n)] or ns  # "Timekilling Time" over "Intervallo 6.5"
        if ns:
            out[c] = " / ".join(ns[:2])
    return out


def label(c, named, loc=None):
    """A code's display name: its stages' chapters, else the game's own name for a Mirror Dungeon season (mirror<N>) or a
    Railway line (refraction<N>), else the Walpurgis Night numbering, else the code itself."""
    if c in named:
        part = re.match(r"^a\d+c\d+p(\d+)$", c)  # a Canto ships in parts: Canto VII · part 2
        return named[c] + (f" · part {part[1]}" if part else "")
    en = (loc or {}).get("en", {})
    m = re.match(r"^mirror(?:dungeon)?(\d+)$", c)
    if m and (en.get("MirrorDungeonName", {}).get(f"mirrordungeon_name_{m[1]}") or {}).get("content"):
        return "Mirror Dungeon: " + en["MirrorDungeonName"][f"mirrordungeon_name_{m[1]}"]["content"]
    m = re.match(r"^refraction(\d+)$", c)
    if m and (en.get("RailwayDungeon", {}).get(int(m[1])) or {}).get("name"):
        return "Refraction Railway: " + en["RailwayDungeon"][int(m[1])]["name"]
    m = WALPURGIS.match(c)
    return f"Walpurgis Night {m[1]}" if m else c


STATIC = ("part", "enemy", "abnormality-unit", "assistant", "ego", "personality", "announcer", "battle-story", "battle-ab",
          "battle-dungeon", "battle-mirrordungeon", "battle-railway-dungeon", "battle-bossraid", "battle-exp-dungeon",
          "battle-thread-dungeon")
LOC_TABLES = ("UnlockCode", "StageChapterText", "MirrorDungeonName", "RailwayDungeon")


class Tagger:
    """Which release codes an entry's rows came from, kind by kind; the Event facet from them (rebuild_entities)."""
    def __init__(self, static, sources, loc):
        from . import encounters
        self.src, self.loc = sources, loc
        def by_id(*tables):
            return {(t, r.get("id")): sources[id(r)] for t in tables for r in static.get(t, []) if isinstance(r, dict) and id(r) in sources}
        self.unit = {k[1]: c for k, c in by_id("enemy", "abnormality-unit", "assistant").items()}
        self.stage = by_id(*[t for t in STATIC if t.startswith("battle-")])
        self.ego = {k[1]: c for k, c in by_id("ego").items()}
        self.identity = {k[1]: c for k, c in by_id("personality").items()}
        self.announcer = {k[1]: c for k, c in by_id("announcer").items()}
        stage_sub = {n.get("stageId"): sc["id"] for p in static.get("part", []) for sc in p.get("subchapterList") or []
                     for n in sc.get("stageNodeList") or []}
        from collections import Counter
        votes = {}
        for (t, sid), c in self.stage.items():
            if sid in stage_sub:
                votes.setdefault(stage_sub[sid], Counter())[c] += 1
        self.sub = {sub: v.most_common(1)[0][0] for sub, v in votes.items()}  # a subchapter: its stages' release
        self.maps = {}  # battle map -> codes of the stages fighting on it
        for (t, sid), c in self.stage.items():
            for s in static.get(t, []):
                if s.get("id") == sid:
                    for w in s.get("waveList") or []:
                        m = (w.get("battleMapInfo") or {}).get("mapName")
                        if m:
                            self.maps.setdefault(m, set()).add(c)
                    break
        self.named = names(static, sources, encounters.chapters(static, loc), stage_sub)
        self.story = {}  # dialogue story id -> code, for the story voice banks (Audio) built after Story

    def codes(self, kind, e):
        d = e.data
        if kind == "enemy":
            return {self.unit[u["id"]] for u in d.get("units") or [] if u.get("id") in self.unit}
        if kind == "encounter":
            c = self.stage.get((d.get("table"), d.get("stage")))
            return {c} if c else set()
        if kind == "ego":
            c = self.ego.get(int(e.key)) if e.key.isdigit() else None
            return {c} if c else set()
        if kind == "identity":
            c = self.identity.get(int(e.key)) if e.key.isdigit() else None
            return {c} if c else set()
        if kind == "story" and d.get("type") == "dialogue":
            c = self.sub.get(d.get("subchapter"))
            if c:
                self.story[d["story"]] = c
            return {c} if c else set()
        if kind == "story" and d.get("type") == "cutscene":  # the releases of the units whose appearance it carries
            return {self.unit[u] for a in d.get("appearances") or [] for u in a["units"] if u in self.unit}
        if kind == "audio":
            c = self.story.get(e.key)
            return {c} if c else set()
        if kind == "background" and d.get("type") == "battle":
            return set(self.maps.get(d.get("map"), ()))
        if kind == "resource" and d.get("announcer_id") is not None:
            c = self.announcer.get(d["announcer_id"])
            return {c} if c else set()
        return set()

    def facets(self, kind, e):
        from .kinds import Facet
        return [Facet("event", c, {"en": label(c, self.named, self.loc)}) for c in sorted(self.codes(kind, e))]
