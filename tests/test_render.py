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
