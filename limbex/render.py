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


def parts(clip, t):
    """[(image, x, y)] back to front: x, y = the image's top-left relative to the body's pivot (y down)."""
    out, lays = [], clip.get("layers") or []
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


def compose(clip, t, box=None, background=(0, 0, 0, 0)):
    """One assembled frame. box = (left, top, right, bottom) around the pivot to keep a fixed framing across a clip
    (see bounds); default: tight around this frame."""
    ps = parts(clip, t)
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
