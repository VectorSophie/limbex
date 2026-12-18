from PIL import Image

from limbex import render


def _png(tmp_path, name, w, h, color):
    p = tmp_path / name; Image.new("RGBA", (w, h), color).save(p); return str(p)


def test_layers_are_placed_by_their_offset_from_the_body_pivot(tmp_path):
    body = _png(tmp_path, "b.png", 10, 20, (255, 0, 0, 255)); head = _png(tmp_path, "h.png", 4, 4, (0, 0, 255, 255))
    clip = {"frames": [{"t": 0, "file": body, "px": 5, "py": 20, "w": 10, "h": 20}],
            "layers": [{"front": True, "frames": [{"t": 0, "file": head, "px": 2, "py": 2, "w": 4, "h": 4, "on": True,
                                                   "dx": 0, "dy": 30, "sx": 1, "sy": 1}]}]}
    im = render.compose(clip, 0)
    assert im.size == (10, 32)  # head centred 30 px above the feet, body 20 px tall: an 8 px gap between them
    assert im.getpixel((5, 2))[2] == 255 and im.getpixel((5, 30))[0] == 255 and im.getpixel((5, 10))[3] == 0


def test_a_mirrored_layer_mirrors_its_pivot(tmp_path):
    img = _png(tmp_path, "a.png", 10, 2, (0, 255, 0, 255))
    f = {"t": 0, "file": img, "px": 0, "py": 2, "w": 10, "h": 2, "on": True, "dx": 0, "dy": 0, "sx": -1, "sy": 1}
    ((im, x, y),) = render.parts({"frames": [], "layers": [{"frames": [f]}]}, 0)
    assert x == -10  # pivot at the left edge becomes the right edge: the sprite extends to the left


def test_write_sequence_exports_fixed_framing_frames_and_a_manifest(tmp_path):
    import json
    body = _png(tmp_path, "b.png", 10, 20, (255, 0, 0, 255))
    clip = {"name": "S1", "action": "S1", "variant": None, "label": {"en": "Deflect"},
            "frames": [{"t": 0, "file": body, "px": 5, "py": 20, "w": 10, "h": 20}, {"t": 0.1, "file": body, "px": 0, "py": 20, "w": 10, "h": 20}]}
    files, info = render.write_sequence(clip, tmp_path / "out", fps=10)
    assert len(files) == 2 and all(Image.open(f).size == Image.open(files[0]).size for f in files)  # one framing for the clip
    m = json.loads((tmp_path / "out" / "animation.json").read_text(encoding="utf-8"))
    assert m["fps"] == 10 and m["frames"] == 2 and m["action"] == "S1" and m["label"] == {"en": "Deflect"} and "pivot" in m


def _c(action, choice, end=1.0):
    return {"action": action, "choice": choice, "params": [{"name": "form", "values": ["base", "Ride"]}, {"name": "promotion", "values": ["b", "a"]}][:len(choice)],
            "frames": [{"t": 0, "file": None}, {"t": end, "file": None}]}


def test_select_keeps_the_asked_actions_and_parameter_values_only():
    clips = [_c("S1", ["base", "b"]), _c("S1", ["Ride", "b"]), _c("S1", ["Ride", "a"]), _c("S2", ["base", "b"]), {"name": "raw", "frames": []}]
    assert render.select(clips, None) == clips[:4]  # every valid variant; raw clips aren't animations
    assert render.select(clips, {"actions": ["S1"], "choice": {"form": "Ride"}}) == clips[1:3]
    assert render.select(clips, {"actions": ["S1"], "choice": {"form": "Ride", "promotion": "a"}}) == [clips[2]]


def test_summary_counts_animations_and_frames_at_the_frame_rate():
    clips = [_c("S1", ["base", "b"], 1.0), _c("S2", ["base", "b"], 2.0)]
    assert render.summary(clips, None, fps=10) == {"animations": 2, "frames": 11 + 21, "seconds": 3.0}


def test_write_sequence_as_a_sheet_or_animated_image(tmp_path):
    import json
    body = _png(tmp_path, "b.png", 10, 20, (255, 0, 0, 255))
    clip = {"name": "S1", "action": "S1", "frames": [{"t": 0, "file": body, "px": 5, "py": 20, "w": 10, "h": 20},
                                                      {"t": 0.1, "file": body, "px": 2, "py": 20, "w": 10, "h": 20},
                                                      {"t": 0.2, "file": body, "px": 0, "py": 20, "w": 10, "h": 20}]}  # distinct: webp merges repeats
    files, m = render.write_sequence(clip, tmp_path / "sheet", fps=10, fmt="sheet")
    sheet = Image.open(next(f for f in files if f.endswith("sheet.png")))
    fw, fh = m["frame_size"]
    assert m["frames"] == 3 and len(m["sheet"]) == 3 and sheet.size[0] >= fw and sheet.size[0] * sheet.size[1] >= 3 * fw * fh
    for fmt in ("webp", "gif"):
        files, m = render.write_sequence(clip, tmp_path / fmt, fps=10, fmt=fmt)
        im = Image.open(next(f for f in files if f.endswith("." + fmt)))
        assert getattr(im, "n_frames", 1) == 3, fmt
    assert json.loads((tmp_path / "gif" / "animation.json").read_text())["format"] == "gif"
