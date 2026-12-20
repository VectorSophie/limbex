"""Encounters from the game's own stage data: for every combat unit, where it appears (mode and a readable context),
its place in the stage (main, reinforcement, hidden) and the role the data gives it there. Roles keep their
encounter: a unit can be a boss in one place and an ordinary enemy in another. Only what the data marks becomes a
role; community tiers (mid-boss...) are curated separately (see docs/enemies.md#enemy-data-model).

Data used: part (story chapters), battle-story / battle-ab / battle-dungeon / dungeonMap, mirrordungeon-theme-floor
+ battle-mirrordungeon, railway-dungeon + battle-railway-dungeon, boss-raid + battle-bossraid (Reflectrial),
schema-craft + schema-craft-enemy-set, battle-exp-dungeon / battle-thread-dungeon (Luxcavation).
"""
import re

# the hard pools are the 정예 전투 (elite) nodes the Mirror Dungeon UI lists beside 일반 / 집중 / 환상체 / 보스: inferred
# from the pool names, the game doesn't label them
MD_POOLS = {"bossPool": "boss", "hardBattlePool": "elite", "hardAbBattlePool": "elite", "battlePool": None, "abBattlePool": None}
DUNGEON_NODES = {"boss": "boss", "hard_battle": "elite", "hard_ab_battle": "elite", "battle": None, "ab_battle": None}


def _units(st):
    """[(unit id, place)] of a stage's waves: main, reinforcement (subUnitList), summon (summonList), support
    (assistantUnitList), backup (supportUnitList: enemy units held to enter later), hidden (isHide), or
    reserve: a hidden copy of a unit that also stands visible in the stage (a refill, not a mechanism)."""
    out = []
    for w in st.get("waveList") or []:
        for key, place in (("unitList", "main"), ("subUnitList", "reinforcement"), ("summonList", "summon"), ("assistantUnitList", "support"),
                           ("supportUnitList", "backup")):
            out += [(u["unitID"], "hidden" if u.get("isHide") else place) for u in w.get(key) or []]
    shown = {u for u, p in out if p != "hidden"}
    return [(u, "reserve" if p == "hidden" and u in shown else p) for u, p in out]


def _bgm(st):
    """Boss music a stage plays: evidence only. Its names aren't a tier system ("MiddleBoss" exists for Cantos 5-6 only)."""
    return sorted({b for w in st.get("waveList") or [] for b in w.get("bgmList") or [] if re.search(r"boss", b, re.I)})


def _loc(loc, table, i, *keys):
    e = (loc.get("en", {}).get(table, {}) or {}).get(i) or (loc.get("en", {}).get(table, {}) or {}).get(str(i)) or {}
    for k in keys:
        if e.get(k):
            return re.sub(r"^Clear ", "", e[k])
    return None


def chapters(static, loc):
    """{subchapter id: (mode, context)} from the story structure: part 1 = Cantos, chapter 91 = Intervallos (".5"),
    Walpurgis Nights and events."""
    out = {}
    titles = {k.rsplit("_", 1)[-1]: v.get("chaptertitle") for k, v in (loc.get("en", {}).get("StageChapterText") or {}).items()
              if isinstance(k, str) and v.get("chaptertitle")}  # chapter_<region>_<subchapter id>
    for p in static.get("part", []):
        for s in p.get("subchapterList") or []:
            name = _loc(loc, "UnlockCode", s["id"], "relatedChapterText", "openCondition")
            num = s.get("subChapterNumber")
            if not name and p["id"] == 91 and not (num and num.endswith(".5")):  # events without unlock text (the collaboration)
                name = titles.get(str(s["id"]))
            num = s.get("subChapterNumber")
            if name and "Walpurgis" in name:
                mode = "walpurgis"
            elif p["id"] == 91 and not (num and num.endswith(".5")):
                mode = "event"
            else:
                mode = "story"
            out[s["id"]] = (mode, name or (f"Intervallo {num}" if num and num.endswith(".5") else f"Chapter {num or s['id']}"))
    return out


def by_unit(static, loc):
    """{unit id: [{mode, context, stage, format, role, place, featured, bgm, basis}]} with one entry per (stage, place). role is the
    encounter's tier (a boss fight's adds share it); featured says whether the data names this unit as that fight's
    boss (True / False), or None where the mode names nobody. basis: "game" where the data states the role, "inferred"
    where limbex reads it from unlabelled structure (Mirror Dungeon hard pools as elite)."""
    enc, done = {}, set()

    def add(st, mode, context, role, named=None, basis="game"):
        if st is None:
            return
        fmt, bgm = "focused" if st.get("stageType") == "Abnormality" else "regular", _bgm(st)
        for u, place in _units(st):
            if (u, place, st["id"], mode, context, role) in done:  # parts list a stage more than once
                continue
            done.add((u, place, st["id"], mode, context, role))
            enc.setdefault(u, []).append({"mode": mode, "context": context, "stage": st["id"], "table": st.get("_table"), "format": fmt,
                                          "role": role, "place": place, "featured": None if named is None else u in named, "bgm": bgm,
                                          "basis": basis if role else "game"})
    stages = {t: {s["id"]: dict(s, _table=t) for s in static.get(t, [])} for t in
              ("battle-story", "battle-ab", "battle-dungeon", "battle-mirrordungeon", "battle-railway-dungeon", "battle-bossraid",
               "battle-exp-dungeon", "battle-thread-dungeon")}
    story = {}  # stage ids repeat across battle-story and battle-ab (85 in 2026-12): a story node plays both
    for t in ("battle-story", "battle-ab"):
        for sid, st in stages[t].items():
            story.setdefault(sid, []).append(st)
    chap = chapters(static, loc)
    placed = set()
    for p in static.get("part", []):  # story stages in their chapters; a boss stage marks its units
        for s in p.get("subchapterList") or []:
            mode, ctx = chap.get(s["id"], ("story", str(s["id"])))
            for n in s.get("stageNodeList") or []:
                for st in story.get(n.get("stageId"), []):
                    placed.add(st["id"])
                    add(st, mode, ctx, "boss" if st.get("includeBoss") else None)
    for d in static.get("dungeonMap", []):  # Intervallo / event dungeons: node types mark hard and boss fights
        mode, ctx = chap.get(d["id"] // 100, ("story", str(d["id"])))
        for fl in d.get("floors") or []:
            for sec in fl.get("sectors") or []:
                for n in sec.get("nodes") or []:
                    sid = n.get("encounterId")
                    for st in [stages["battle-dungeon"][sid]] if sid in stages["battle-dungeon"] else story.get(sid, []):
                        placed.add(st["id"])
                        add(st, mode, ctx, DUNGEON_NODES.get(str(n.get("encounter")).lower()))
    for st in [*stages["battle-dungeon"].values(), *(x for v in story.values() for x in v)]:  # stages nothing lists
        if st["id"] not in placed:  # (cut or event-only content)
            add(st, "story", "Unlisted stage", "boss" if st.get("includeBoss") else None)
    for th in static.get("mirrordungeon-theme-floor", []):  # theme packs: which pool a stage is drawn from is its role
        name = _loc(loc, "MirrorDungeonTheme", th["id"], "name") or f"Theme pack {th['id']}"
        shown = set((th.get("uiConfigs") or {}).get("showBossIds") or []) or None
        for pool, role in MD_POOLS.items():
            for sid in (th.get("mapGenOption") or {}).get(pool) or []:
                add(stages["battle-mirrordungeon"].get(sid), "mirror_dungeon", name, role, shown if pool == "bossPool" else None,
                    "inferred" if role == "elite" else "game")
    for line in static.get("railway-dungeon", []):
        num = (line.get("uiConfig") or {}).get("railwayLineNumber") or line["id"]
        ctx = f"Line {num}" + (" (BokGak)" if (line.get("uiConfig") or {}).get("isBokgak") else "")
        bosses = set(line.get("bossUnitIdList") or [])
        for node in line.get("sector") or []:
            st = stages["battle-railway-dungeon"].get(node.get("stageId"))
            if st is None:
                continue
            boss = node.get("isBossNode") or {u for u, _ in _units(st)} & bosses  # the line's named bosses, wherever they stand
            add(st, "railway", ctx, "boss" if boss else None, (bosses or None) if boss else None)
    for raid in static.get("boss-raid", []):  # Reflectrial: each difficulty has a main unit
        for diff in raid.get("difficulties") or []:
            st = stages["battle-bossraid"].get(diff.get("stageId"))
            main = (diff.get("uiConfigs") or {}).get("mainUnitId")
            if st is None:
                continue
            ctx = f"Raid {raid['id']} ({str(diff.get('difficulty', '')).title()})"
            add(st, "reflectrial", ctx, "boss", {main} if main else None)  # every raid is a boss fight
    finals = {b.get("enemySetId") for sc in static.get("schema-craft", []) for b in sc.get("finalBossList") or []}
    for s in static.get("schema-craft-enemy-set", []):  # Schemacraft: the set id carries the role (F<n><N|E|B><nn>),
        m = re.match(r"F(\d+)([NEB])(\d+)", str(s.get("id")))  # its own kind field doesn't; finalBossList names the finals
        role = "final_boss" if s.get("id") in finals else {"E": "elite", "B": "boss"}.get(m[2]) if m else None
        lists = {k: [{"unitID": e["unitId"]} for e in s.get(src) or [] if isinstance(e, dict)]
                 for k, src in (("unitList", "enemies"), ("subUnitList", "refill"), ("summonList", "summons"))}
        label = set(re.split(r"\s*·\s*", s.get("label") or "")) - {""}  # the set's label names its featured units
        named = {e["unitId"] for e in s.get("enemies") or [] if isinstance(e, dict) and e.get("name") in label} or None
        add({"id": s.get("id"), "stageType": None, "waveList": [lists], "_table": "schema-craft-enemy-set"}, "schemacraft",
            f"Floor {s.get('floor')}", role, named)
    listed = {(x["mode"], x["stage"]) for rows in enc.values() for x in rows}
    for table, mode in (("battle-mirrordungeon", "mirror_dungeon"), ("battle-railway-dungeon", "railway"), ("battle-bossraid", "reflectrial")):
        for st in stages[table].values():  # rotated-out packs and lines: nothing references the stage any more
            if (mode, st["id"]) not in listed:
                add(st, mode, "Unlisted stage", None)
    for table, ctx in (("battle-exp-dungeon", "EXP"), ("battle-thread-dungeon", "Thread")):
        for st in stages[table].values():
            add(st, "luxcavation", ctx, None)
    return enc
