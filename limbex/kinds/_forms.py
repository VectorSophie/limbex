"""Grouping one enemy's appearance prefabs, by evidence the data carries (docs/game-data-notes.md#phases-and-forms):

- phase prefabs: the same name stem with a phase suffix (`_2p`, `2p`, `_Phase4`); the unsuffixed or first-phase prefab
  is the base;
- transformations (`_Awaken`, `_Erosion`), mode copies (`_Mirror`) and numbered versions (`_v1`) of a base with that stem;
- companions: prefabs whose name extends the base's stem (`RealDon_Car_Barber`) or share an appearance id with one of
  its members (`8106_MobiDick_Heart`), and whose units stand in the same stage as the boss's. Their relation is their
  place there: only hidden -> mechanism, summoned -> summon, otherwise actor. A shared appearance id links even without
  a shared stage (units spawned by script), as "component": linked, role unknown. A name alone links nothing.

Each prefab stays its own exportable asset; grouping only says how they relate."""
import re

PHASE = re.compile(r"(?:_Phase(\d+)|_?(\d+)p)$", re.I)
FORMS = {"awaken": "transformation", "erosion": "transformation", "mirror": "mode_copy"}


def parse(app):
    """-> (appearance id, stem, phase number or None, [form words])"""
    m = re.match(r"(\d+)_(.+?)Appearance$", app)
    if not m:
        return None, app, None, []
    body, forms, phase = m[2], [], None
    while True:
        p = PHASE.search(body)
        tail = body.rsplit("_", 1)
        if p and phase is None:
            phase, body = int(p[1] or p[2]), body[:p.start()]
        elif len(tail) == 2 and (tail[1].lower() in FORMS or re.fullmatch(r"v\d+", tail[1])):
            forms.insert(0, tail[1]); body = tail[0]
        else:
            return m[1], body, phase, forms


def _relation(places):
    if "summon" in places:
        return "summon"
    if places and places <= {"hidden", "reserve"}:
        return "mechanism"
    return "actor"


def group(apps, together, chains=()):
    """apps: appearance names; together: {(app, other app): {places of app's units in stages where other's units fight}};
    chains: the game's phase chains (a unit's phaseIDList as appearances, in order).
    -> {base app: [{appearance, relation, phase?, form?, evidence}]} for every base with at least one member."""
    info = {a: parse(a) for a in apps}
    out, placed = {}, {}
    for ch in chains:  # the data's own phase order wins; names only add to it
        seq = [a for i, a in enumerate(ch) if a in info and a not in ch[:i]]
        if len(seq) < 2 or any(a in placed for a in seq):
            continue
        out[seq[0]] = [{"appearance": a, "relation": "base" if n == 1 else "phase", "phase": n, "evidence": ["phaseIDList"]}
                       for n, a in enumerate(seq, 1)]
        placed.update({a: seq[0] for a in seq})
    by_stem = {}
    for a, (i, stem, ph, forms) in info.items():
        by_stem.setdefault(stem.lower(), []).append(a)
    for stem, members in by_stem.items():
        roots = [a for a in members if info[a][2] is None and not info[a][3]] or \
                sorted((a for a in members if info[a][2] is not None and not info[a][3]), key=lambda a: info[a][2])[:1]
        if not roots or len(members) < 2:
            continue
        base = placed.get(min(roots, key=len), min(roots, key=len))
        phased = any(info[a][2] is not None for a in members)
        g = out.setdefault(base, [{"appearance": base, "relation": "base", "phase": 1 if phased else None, "evidence": ["name stem"]}])
        placed[base] = base
        for a in sorted(members, key=lambda a: (info[a][2] or 0, a)):
            if a == base:
                continue
            if placed.get(a) == base:  # already a phase from the chain: the name agrees
                next(m for m in g if m["appearance"] == a)["evidence"].append("name suffix")
                continue
            i, _, ph, forms = info[a]
            if forms:
                kinds = {FORMS.get(f.lower(), "version") for f in forms}
                kind = next(k for k in ("mode_copy", "version", "transformation") if k in kinds)
                g.append({"appearance": a, "relation": kind, "form": "_".join(forms), "evidence": [f"name suffix _{'_'.join(forms)}"]})
            elif ph is not None:
                g.append({"appearance": a, "relation": "phase", "phase": ph, "evidence": [f"name suffix phase {ph}"]})
            else:
                continue
            placed[a] = base
    roots = {info[a][1].lower(): placed.get(a, a) for a in apps if info[a][2] in (None, 1) and not info[a][3]}
    for a in apps:  # companions
        if a in placed:
            continue
        i, stem, _, _ = info[a]
        for rstem, base in roots.items():
            members = [m["appearance"] for m in out.get(base, [])] or [base]
            same_id = any(info[m][0] == i for m in members if m != a)
            linked = stem.lower().startswith(rstem + "_") or same_id
            places = set().union(*(together.get((a, m), set()) for m in members))
            if base == a or not linked or not (places or same_id):
                continue
            g = out.setdefault(base, [{"appearance": base, "relation": "base", "phase": None, "evidence": ["name stem"]}])
            why = ["same appearance id"] if same_id else ["name extends the stem"]
            if places:
                g.append({"appearance": a, "relation": _relation(places), "evidence": why + ["fights in the same stages: " + ", ".join(sorted(places))]})
            else:  # an appearance id is strong enough to link, not to say what it does there
                g.append({"appearance": a, "relation": "component", "evidence": why + ["in no stage with it"]})
            placed[a] = base
            break
    return out
