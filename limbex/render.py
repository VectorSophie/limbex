"""Assembled frames from preview animation data (preview.make_anim): the body and every layer placed the way the
inspector draws them, so exports and previews agree. Pure Pillow; game pixels, y up for layer offsets."""
from PIL import Image


def frame_at(frames, t):
    """The frame showing at time t (the last one starting at or before t)."""
    best = frames[0] if frames else None
    for f in frames:
        if f["t"] <= t:
            best = f
        else:
            break
    return best


def _sprite(f, sx=1.0, sy=1.0):
    im = Image.open(f["file"]).convert("RGBA")
    w, h = max(1, round(f["w"] * abs(sx))), max(1, round(f["h"] * abs(sy)))
    if im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    px, py = f["px"] * abs(sx), f["py"] * abs(sy)
    if sx < 0:  # mirrored: the pivot mirrors with it
        im, px = im.transpose(Image.FLIP_LEFT_RIGHT), w - px
    if sy < 0:
        im, py = im.transpose(Image.FLIP_TOP_BOTTOM), h - py
    return im, px, py


def parts(clip, t, scenery=False):
    """[(image, x, y)] back to front: x, y = the image's top-left relative to the body's pivot (y down). scenery: also
    the backdrop map and camera overlays (layer roles "map" / "camera"), left out of character frames by default."""
    out, lays = [], [ly for ly in clip.get("layers") or [] if scenery or ly.get("role", "unit") == "unit"]
    for pass_ in range(3):  # layers behind the body, the body, layers in front
        if pass_ == 1:
            f = frame_at(clip.get("frames") or [], t)
            if f and f.get("file"):
                im, px, py = _sprite(f)
                out.append((im, -px, -py))
            continue
        for ly in lays:
            if bool(ly.get("front")) != (pass_ == 2):
                continue
            g = frame_at(ly.get("frames") or [], t)
            if g and g.get("on") and g.get("file"):
                im, px, py = _sprite(g, g.get("sx", 1), g.get("sy", 1))
                out.append((im, g.get("dx", 0) - px, -g.get("dy", 0) - py))
    return out


def compose(clip, t, box=None, background=(0, 0, 0, 0), scenery=False):
    """One assembled frame. box = (left, top, right, bottom) around the pivot to keep a fixed framing across a clip
    (see bounds); default: tight around this frame."""
    ps = parts(clip, t, scenery)
    if box is None:
        box = bounds([ps])
    l, tp, r, b = box
    canvas = Image.new("RGBA", (max(1, int(r - l)), max(1, int(b - tp))), background)
    for im, x, y in ps:
        canvas.alpha_composite(im, (int(round(x - l)), int(round(y - tp))))
    return canvas


def bounds(frames_parts):
    """Union box of several parts() results (fixed framing for a whole clip)."""
    xs = [(x, y, x + im.width, y + im.height) for ps in frames_parts for im, x, y in ps] or [(0, 0, 1, 1)]
    return (min(a[0] for a in xs), min(a[1] for a in xs), max(a[2] for a in xs), max(a[3] for a in xs))


def times(clip, fps=30):
    end = max([f["t"] for f in clip.get("frames") or []] + [f["t"] for ly in clip.get("layers") or [] for f in ly.get("frames") or []] + [0])
    return [i / fps for i in range(int(end * fps) + 1)]


def select(clips, anim=None):
    """The animations an export asks for. anim: {"actions": [...], "choice": {param name: value}}; missing keys mean
    all (every valid variant). Raw clips without an action aren't animations."""
    anim = anim or {}
    acts, want = anim.get("actions"), anim.get("choice") or {}
    out = []
    for c in clips:
        if not c.get("action") or (acts and c["action"] not in acts):
            continue
        mine = {p["name"]: v for p, v in zip(c.get("params") or [], c.get("choice") or [])}
        if all(mine.get(k, v) == v for k, v in want.items()):
            out.append(c)
    return out


def summary(clips, anim=None, fps=30):
    sel = select(clips, anim)
    n = [len(times(c, fps)) for c in sel]
    return {"animations": len(sel), "frames": sum(n), "seconds": round(sum(x - 1 for x in n) / fps, 2)}


def write_sequence(clip, out_dir, fps=30, background=(0, 0, 0, 0), scenery=False, scale=1.0, fmt="png"):
    """A clip with one framing for the whole clip, plus animation.json (timing, ids, labels, the pivot's position in
    the frame). fmt: png (numbered frames), sheet (one grid PNG, frame rects in the manifest), webp (lossless) or gif
    (animated). -> (files, manifest)."""
    import json
    import math
    import os
    from PIL import Image
    os.makedirs(out_dir, exist_ok=True)
    ts = times(clip, fps)
    box = bounds([parts(clip, t, scenery) for t in ts])

    def frames():  # one at a time: long animations would not fit in memory as a list
        for t in ts:
            im = compose(clip, t, box, background, scenery)
            yield im if scale == 1 else im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    files, extra, n = [], {}, len(ts)
    if fmt == "sheet":
        cols = math.ceil(math.sqrt(n)); rows = math.ceil(n / cols)
        sheet, rects = None, []
        for i, im in enumerate(frames()):
            if sheet is None:
                fw, fh = im.size
                sheet = Image.new("RGBA", (cols * fw, rows * fh), background)
            x, y = (i % cols) * fw, (i // cols) * fh
            sheet.paste(im, (x, y)); rects.append([x, y, fw, fh])
        f = os.path.join(out_dir, "sheet.png"); sheet.save(f, compress_level=4); files.append(f)
        extra = {"sheet": rects, "frame_size": [fw, fh]}
    elif fmt in ("webp", "gif"):
        it = frames(); first = next(it)
        f = os.path.join(out_dir, f"animation.{fmt}")
        first.save(f, save_all=True, append_images=it, duration=round(1000 / fps), loop=0,
                   **({"lossless": True} if fmt == "webp" else {"disposal": 2}))
        files.append(f)
        extra = {"frame_size": list(first.size)}
    else:
        for i, im in enumerate(frames()):
            f = os.path.join(out_dir, f"frame_{i:04d}.png"); im.save(f, compress_level=4); files.append(f)
    m = {"name": clip.get("name"), "action": clip.get("action"), "variant": clip.get("variant"), "label": clip.get("label"),
         "variant_label": clip.get("variant_label"), "timelines": clip.get("timelines"), "format": fmt, "fps": fps, "frames": n,
         "duration": round(n / fps, 4), "scale": scale, "pivot": [round(-box[0] * scale, 1), round(-box[1] * scale, 1)],
         "choice": dict(zip([p["name"] for p in clip.get("params") or []], clip.get("choice") or [])), **extra,
         "params": [{k: p.get(k) for k in ("name", "values", "basis", "muted", "label", "labels", "confidence", "label_source") if p.get(k) is not None}
                    for p in clip.get("params") or []],
         "effects": clip.get("effects", []), "audio": clip.get("audio", []), "events": clip.get("events", []),
         "note": "particle effects and timeline events (moves, stuns) are listed, not drawn"}
    with open(os.path.join(out_dir, "animation.json"), "w", encoding="utf-8") as fh:
        json.dump(m, fh, ensure_ascii=False, indent=1)
    return files, m


def export_entity(sources, folder, out, want=None, png="fast", fps=30, labels=None, anim=None):
    """Worker: every action x valid variant of an entity as assembled-frame PNG sequences under
    out/folder/animations/<action>[/<variant>]/. sources: [(bundle, path_id, view action or None, ctx)]."""
    import os
    import re
    import tempfile
    from . import curated, preview
    if want is not None and "animations" not in want:
        return {"files": [], "counts": {}}
    files = []
    with tempfile.TemporaryDirectory() as tmp:
        for b, pid, action, ctx, *form in sources:  # form: an alternate-form prefab's name, its own folder level
            form = form[0] if form else None
            r = preview.make_anim(b, pid, tmp, *(ctx or (None, (), None, None)), action)
            lab = curated.annotate(r["clips"], (labels or {}).get("entry") or {}, (labels or {}).get("game"))
            fps = int((anim or {}).get("fps", fps))
            for c in select(lab["clips"], anim):
                safe = lambda s: re.sub(r'[\\/:*?"<>|\s]+', "_", str(s)).strip("_") or "_"  # noqa: E731
                sub = os.path.join(out, folder, "animations", *([safe(form)] if form else []), safe(c["action"]),
                                   *([safe(c["variant"])] if c.get("variant") else []))
                fs, _ = write_sequence(c, sub, fps, scale=float((anim or {}).get("scale", 1.0)), fmt=(anim or {}).get("format", "png"))
                files += [{"path": f, "bundle": b, "path_id": pid, "role": "derived"} for f in fs + [os.path.join(sub, "animation.json")]]
    return {"files": files, "counts": {"animations": len(files)}}
