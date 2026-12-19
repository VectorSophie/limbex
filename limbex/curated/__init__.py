"""Curated annotations: human labels for what discovery found (weapon names, phase names, condition meanings).
They label, they never decide what exists: unknown variants keep their internal names, and entries that no longer
match the game's data are reported as stale. One JSON file per entity: curated/<kind>/<key>.json."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _read(f):
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def load(kind, key):
    """The entity's entry over its kind's defaults (<kind>/_default.json: labels true of every entity, e.g. E.G.O
    promotion); default params are marked and never reported stale."""
    e, d = _read(HERE / kind / f"{key}.json"), _read(HERE / kind / "_default.json")
    if d.get("params"):
        e = dict(e, params={**{k: dict(v, default=True) for k, v in d["params"].items()}, **(e.get("params") or {})})
    return e


def load_links(name):
    """A curated id -> annotation table (e.g. ego_abnormality), without its "about" note."""
    return {k: v for k, v in _read(HERE / f"{name}.json").items() if k != "about"}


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
        if c.get("params"):  # structured parameters: each labelled by the curated param whose values it shares
            ps = []
            for p in c["params"]:
                seen_v.update(p["values"])
                cp = next((q for q in params.values() if set(q.get("values") or {}) & set(p["values"])), None)
                ps.append(dict(p, labels={**(p.get("labels") or {}), **({v: cp["values"][v] for v in p["values"] if v in cp["values"]} if cp else {})},  # curated over the kind's own
                               **({"label": cp["label"]} if cp and cp.get("label") else {}),
                               **({"confidence": cp.get("confidence"), "label_source": cp.get("source")} if cp else {})))
            c = dict(c, params=ps)
        cur = acts.get(a)
        lab, src = (cur["label"], cur.get("source", "curated")) if cur else ((game_labels or {}).get(a), "game") if (game_labels or {}).get(a) else (None, None)
        out.append(dict(c, label=lab, label_source=src, variant_label=vlab.get(c.get("variant")) if c.get("variant") is not None else None))
    stale = [f"action {a}" for a in acts if a not in seen_a] + [
        f"variant value {v}" for q in params.values() if not q.get("default") for v in (q.get("values") or {}) if v not in seen_v]
    return {"clips": out, "params": params, "stale": stale}
