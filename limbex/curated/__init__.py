"""Curated annotations: human labels for what discovery found (weapon names, phase names, condition meanings).
They label, they never decide what exists: unknown variants keep their internal names, and entries that no longer
match the game's data are reported as stale. One JSON file per entity: curated/<kind>/<key>.json."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(kind, key):
    f = HERE / kind / f"{key}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def annotate(clips, entry, game_labels=None):
    """clips: preview clips with action/variant(s). -> {"clips", "params", "stale"}; labels with their source."""
    acts, params = entry.get("actions") or {}, entry.get("params") or {}
    vlab = (params.get("variant") or {}).get("values") or {}
    out, seen_a, seen_v = [], set(), set()
    for c in clips:
        a = c.get("action")
        if a is None:
            out.append(c)
            continue
        seen_a.add(a); seen_v.update(c.get("variants") or [])
        cur = acts.get(a)
        lab, src = (cur["label"], cur.get("source", "curated")) if cur else ((game_labels or {}).get(a), "game") if (game_labels or {}).get(a) else (None, None)
        out.append(dict(c, label=lab, label_source=src, variant_label=vlab.get(c.get("variant")) if c.get("variant") is not None else None))
    stale = [f"action {a}" for a in acts if a not in seen_a] + [f"variant value {v}" for v in vlab if v not in seen_v]
    return {"clips": out, "params": params, "stale": stale}
