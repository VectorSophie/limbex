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
