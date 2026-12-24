"""Assembled frames from preview animation data (preview.make_anim): the body and every layer placed the way the
inspector draws them, so exports and previews agree. Pure Pillow; game pixels, y up for layer offsets."""
import re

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


BASIC = re.compile(r"_(Default|Move|Guard|Evade|Damaged|Dead)$")


def select(clips, anim=None):
    """The animations an export asks for. anim: {"actions": [...], "choice": {param name: value}}; missing keys mean
    all (every valid variant). Raw clips without an action aren't animations."""
    anim = anim or {}
    acts, want = anim.get("actions"), anim.get("choice") or {}
    out = []
    for c in clips:
        if not c.get("action") and (m := BASIC.search(c.get("name") or "")):
            c = dict(c, action=m[1])  # a basic loop is a plain clip, not a timeline action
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
    if fmt == "sheet":  # pages of at most SHEET_MAX a side: Godot imports up to 16384, many GPUs stop at 8192
        rects, page_of, pages, sheet, per = [], [], [], None, None
        for i, im in enumerate(frames()):
            if per is None:
                fw, fh = im.size
                cols = max(1, min(math.ceil(math.sqrt(n)), SHEET_MAX // fw)); per = cols * max(1, SHEET_MAX // fh)
            k, j = divmod(i, per)
            if j == 0:
                if sheet is not None:
                    sheet.save(os.path.join(out_dir, pages[-1]), compress_level=4)
                left = min(per, n - i)
                sheet = Image.new("RGBA", (min(cols, left) * fw, math.ceil(left / cols) * fh), background)
                pages.append("sheet.png" if k == 0 else f"sheet_{k + 1}.png")
            x, y = (j % cols) * fw, (j // cols) * fh
            sheet.paste(im, (x, y)); rects.append([x, y, fw, fh]); page_of.append(k)
        sheet.save(os.path.join(out_dir, pages[-1]), compress_level=4)
        extra = {"sheet": rects, "sheet_page": page_of, "pages": pages, "frame_size": [fw, fh]}
        piv = [round(-box[0] * scale, 1), round(-box[1] * scale, 1)]
        for k, pg in enumerate(pages):
            idx = [i for i, p in enumerate(page_of) if p == k]
            write_aseprite(out_dir, clip.get("name") or "animation", {"sheet": [rects[i] for i in idx], "frame_size": [fw, fh],
                                                                      "fps": fps, "pivot": piv}, pg)
            files += [os.path.join(out_dir, pg), os.path.join(out_dir, pg[:-4] + ".json")]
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


SHEET_MAX = 8192


def write_aseprite(out_dir, name, m, image="sheet.png"):
    """<image>.json beside the sheet page in Aseprite's array layout (the de facto sheet format: Godot, Phaser, Unity
    importers)."""
    import json
    import os
    fw, fh = m["frame_size"]
    ms = round(1000 / m["fps"])
    frames = [{"filename": f"{name} {i}", "frame": {"x": x, "y": y, "w": w, "h": h}, "rotated": False, "trimmed": False,
               "spriteSourceSize": {"x": 0, "y": 0, "w": w, "h": h}, "sourceSize": {"w": w, "h": h}, "duration": ms}
              for i, (x, y, w, h) in enumerate(m["sheet"])]
    xs = [r[0] + r[2] for r in m["sheet"]]; ys = [r[1] + r[3] for r in m["sheet"]]
    meta = {"app": "limbex", "image": image, "format": "RGBA8888", "size": {"w": max(xs), "h": max(ys)}, "scale": "1",
            "frameTags": [{"name": name, "from": 0, "to": len(frames) - 1, "direction": "forward"}],
            "pivot": {"x": m["pivot"][0], "y": m["pivot"][1]}}
    with open(os.path.join(out_dir, image[:-4] + ".json"), "w", encoding="utf-8") as fh_:
        json.dump({"frames": frames, "meta": meta}, fh_, indent=1)


def write_godot(root, entries):
    """root/spriteframes.tres (one animation per entry) + root/animated_sprite.tscn (an AnimatedSprite2D whose origin is
    the character's pivot). entries: [(animation name, sheet dir, animation.json manifest)]. Each frame is an
    AtlasTexture of its sheet; margins put every action on one canvas with one pivot, without padding pixels."""
    import os
    left = max(m["pivot"][0] for _, _, m in entries); top = max(m["pivot"][1] for _, _, m in entries)
    W = left + max(m["frame_size"][0] - m["pivot"][0] for _, _, m in entries)
    H = top + max(m["frame_size"][1] - m["pivot"][1] for _, _, m in entries)
    n = lambda v: f"{v:g}"  # noqa: E731
    ext, sub, anims = [], [], []
    for i, (name, d, m) in enumerate(entries, 1):
        ids = []
        for pg in m.get("pages") or ["sheet.png"]:
            rel = os.path.relpath(os.path.join(d, pg), root).replace(os.sep, "/")
            ids.append(f"{i}_{len(ids)}"); ext.append(f'[ext_resource type="Texture2D" path="{rel}" id="{ids[-1]}"]')
        fw, fh = m["frame_size"]; px, py = m["pivot"]
        frames = []
        for j, (x, y, w, h) in enumerate(m["sheet"]):
            sid = f"a{i}_{j}"
            pid = ids[(m.get("sheet_page") or [0] * len(m["sheet"]))[j]]
            sub.append(f'[sub_resource type="AtlasTexture" id="{sid}"]\natlas = ExtResource("{pid}")\n'
                       f"region = Rect2({n(x)}, {n(y)}, {n(w)}, {n(h)})\nmargin = Rect2({n(left - px)}, {n(top - py)}, {n(W - fw)}, {n(H - fh)})")
            frames.append(f'{{"duration": 1.0, "texture": SubResource("{sid}")}}')
        anims.append(f'{{"frames": [{", ".join(frames)}], "loop": true, "name": &"{name}", "speed": {n(m["fps"])}}}')
    with open(os.path.join(root, "spriteframes.tres"), "w", encoding="utf-8") as f:
        f.write(f'[gd_resource type="SpriteFrames" load_steps={len(ext) + len(sub) + 1} format=3]\n\n' + "\n".join(ext) + "\n\n"
                + "\n\n".join(sub) + "\n\n[resource]\nanimations = [" + ", ".join(anims) + "]\n")
    with open(os.path.join(root, "animated_sprite.tscn"), "w", encoding="utf-8") as f:
        f.write('[gd_scene load_steps=2 format=3]\n\n[ext_resource type="SpriteFrames" path="spriteframes.tres" id="1"]\n\n'
                f'[node name="Character" type="AnimatedSprite2D"]\nsprite_frames = ExtResource("1")\nanimation = &"{entries[0][0]}"\n'
                f"centered = false\noffset = Vector2({n(-left)}, {n(-top)})\n")


ATLAS_MAX = 4096


def write_spine(clips, out_dir, name):
    """Battle animations as one Spine 4.2 skeleton: out_dir/<name>.json + .atlas + pages. clips: selected clips with
    "action" (and "variant"). Limbus battle animation is whole-body poses swapped per frame plus layers (weapons,
    parts) with position, scale and on/off, so: a "body" slot on the root keyed by attachment, and per layer a bone
    (stepped translate / scale) with its own slot, ordered back layers, body, front layers. Times are the game's own."""
    import json
    import os
    import re as _re
    os.makedirs(out_dir, exist_ok=True)
    regions, size, atts = {}, {}, {}  # file -> region name, region -> (w, h), slot -> {region: attachment}
    back, front, anims = [], [], {}
    slot_id = lambda ly, i: _re.sub(r"[^A-Za-z0-9_.-]+", "_", str(ly.get("renderer") or ly.get("name") or f"layer{i}"))  # noqa: E731

    def region(f):
        if f["file"] not in regions:
            regions[f["file"]] = r = f"f{len(regions)}"
            size[r] = Image.open(f["file"]).size
        return regions[f["file"]]

    def attach(slot, f):
        r = region(f)
        w, h = size[r]
        atts.setdefault(slot, {})[r] = {"x": round(w / 2 - f["px"] * w / f["w"], 2), "y": round(f["py"] * h / f["h"] - h / 2, 2),
                                        "width": w, "height": h}
        return r
    for c in clips:
        nm = "_".join(str(x) for x in (c["action"], c.get("variant")) if x)
        slots, bones = {}, {}
        keys = [{"time": round(f["t"], 4), "name": attach("body", f) if f.get("file") else None} for f in c.get("frames") or []]
        keys = [k for i, k in enumerate(keys) if i == 0 or k["name"] != keys[i - 1]["name"]]  # frames are sampled: keep changes
        if keys:
            slots["body"] = {"attachment": keys}
        for i, ly in enumerate(ly for ly in c.get("layers") or [] if ly.get("role", "unit") == "unit"):
            sid = slot_id(ly, i)
            if sid not in back + front:
                (front if ly.get("front") else back).append(sid)
            ak, tk, sk = [], [], []
            for g in ly.get("frames") or []:
                if not g:
                    continue
                t = round(g["t"], 4)
                on = g.get("on") and g.get("file")
                ak.append({"time": t, "name": attach(sid, g) if on else None})
                if on:
                    tk.append({"time": t, "x": g.get("dx", 0), "y": g.get("dy", 0), "curve": "stepped"})
                    sk.append({"time": t, "x": g.get("sx", 1), "y": g.get("sy", 1), "curve": "stepped"})
            dedup = lambda ks, f: [k for i, k in enumerate(ks) if i == 0 or f(k) != f(ks[i - 1])]  # noqa: E731
            ak, tk, sk = dedup(ak, lambda k: k["name"]), dedup(tk, lambda k: (k["x"], k["y"])), dedup(sk, lambda k: (k["x"], k["y"]))
            if ak:
                slots[sid] = {"attachment": ak}
            if tk:
                bones[sid] = {"translate": tk, "scale": sk}
        anims[nm] = {k: v for k, v in (("slots", slots), ("bones", bones)) if v}
    # atlas: shelf-pack every region onto pages of at most ATLAS_MAX a side
    order = sorted(size, key=lambda r: -size[r][1])
    pages, place, x, y, row = [[]], {}, 0, 0, 0
    for r in order:
        w, h = size[r]
        if x + w > ATLAS_MAX:
            x, y, row = 0, y + row, 0
        if y + h > ATLAS_MAX:
            pages.append([]); x, y, row = 0, 0, 0
        place[r] = (len(pages) - 1, x, y); pages[-1].append(r)
        x, row = x + w + 2, max(row, h + 2)
    by_file = {v: k for k, v in regions.items()}
    os.makedirs(os.path.join(out_dir, "images"), exist_ok=True)
    for r, f in by_file.items():  # one PNG per attachment: what Spine's Import Data needs to rebuild an editable project
        Image.open(f).convert("RGBA").save(os.path.join(out_dir, "images", f"{r}.png"), compress_level=4)
    lines = []
    for k, rs in enumerate(pages):
        pw = max([place[r][1] + size[r][0] for r in rs] + [1]); ph = max([place[r][2] + size[r][1] for r in rs] + [1])
        img = Image.new("RGBA", (pw, ph))
        for r in rs:
            img.paste(Image.open(by_file[r]).convert("RGBA"), place[r][1:])
        pg = f"{name}.png" if k == 0 else f"{name}_{k + 1}.png"
        img.save(os.path.join(out_dir, pg), compress_level=4)
        lines += ([""] if lines else []) + [pg, f"size:{pw},{ph}", "filter:Linear,Linear", "pma:false"]
        lines += [x for r in rs for x in (r, f"bounds:{place[r][1]},{place[r][2]},{size[r][0]},{size[r][1]}")]
    with open(os.path.join(out_dir, f"{name}.atlas"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    names = back + ["body"] + front
    sk = {"skeleton": {"spine": "4.2.11", "images": "./images/", "audio": ""},
          "bones": [{"name": "root"}] + [{"name": n, "parent": "root"} for n in back + front],
          "slots": [{"name": n, "bone": "root" if n == "body" else n} for n in names],
          "skins": [{"name": "default", "attachments": {n: atts[n] for n in names if n in atts}}],
          "animations": anims}
    with open(os.path.join(out_dir, f"{name}.json"), "w", encoding="utf-8") as fh:
        json.dump(sk, fh, indent=1)
    return [os.path.join(out_dir, f) for f in [f"{name}.json", f"{name}.atlas"] + [f"{name}.png" if k == 0 else f"{name}_{k + 1}.png" for k in range(len(pages))]
            + [os.path.join("images", f"{r}.png") for r in by_file]]


def export_entity(sources, folder, out, want=None, png="fast", fps=30, labels=None, anim=None):
    """Worker: every action x valid variant of an entity as assembled-frame PNG sequences under
    out/folder/animations/<action>[/<variant>]/. sources: [(bundle, path_id, view action or None, ctx)]."""
    import os
    import re
    import tempfile
    from . import curated, preview
    if want is not None and not {"animations", "spine_battle"} & set(want):
        return {"files": [], "counts": {}}
    frames_too = want is None or "animations" in want
    files, godot, rig = [], {}, {}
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
                rig.setdefault(form, []).append(c)
                if not frames_too:
                    continue
                fs, m = write_sequence(c, sub, fps, scale=float((anim or {}).get("scale", 1.0)), fmt=(anim or {}).get("format", "sheet"))  # one sheet per animation: frame PNGs only when chosen
                files += [{"path": f, "bundle": b, "path_id": pid, "role": "derived"} for f in fs + [os.path.join(sub, "animation.json")]]
                if m.get("sheet"):
                    root = os.path.join(out, folder, "animations", *([safe(form)] if form else []))
                    godot.setdefault(root, []).append(("_".join(safe(x) for x in (c["action"], c.get("variant")) if x), sub, m))
        if want is None or "spine_battle" in want:  # inside the block: the clips' frame images live in tmp
            for form, cs in rig.items():
                d = os.path.join(out, folder, *(["forms", safe(form)] if form else []), "spine", "battle")
                files += [{"path": f, "bundle": "", "path_id": 0, "role": "derived"} for f in write_spine(cs, d, safe(os.path.basename(folder)) + (f"_{safe(form)}" if form else ""))]
    for root, entries in godot.items():  # Godot: one SpriteFrames and AnimatedSprite2D per character (and form)
        write_godot(root, entries)
        files += [{"path": os.path.join(root, f), "bundle": "", "path_id": 0, "role": "derived"} for f in ("spriteframes.tres", "animated_sprite.tscn")]
    return {"files": files, "counts": {"animations": len(files)}}
