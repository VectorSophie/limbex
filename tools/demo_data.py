"""Build a demonstration data folder: a small catalog of invented identities and E.G.O with original placeholder art
and animations drawn here, no game files and no game interface resources (the window uses its fallback look).
For screenshots and for trying the interface without the game:

    python tools/demo_data.py <folder>
    LIMBEX_APPDIR=<folder> limbex            (or build/app/limbex with LIMBEX_PYTHON in a checkout)
"""
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from limbex import catalog, preview  # noqa: E402
from limbex.kinds import Entity, Facet  # noqa: E402

PALETTE = [(152, 0, 0), (176, 128, 72), (214, 196, 160), (92, 62, 40), (60, 20, 24), (120, 140, 150), (200, 90, 40)]
TEAMS = [("1", "Lantern Office"), ("2", "Bramble Archive"), ("3", "Tide Works"), ("4", "Ninth Choir")]
FIRST = ["Lantern", "Night Watch", "Glass", "Archive", "Thorn", "Ledger", "Tide", "Harbour", "Brass", "Choir", "Bell",
         "Silent", "Ash", "Velvet", "Iron", "Paper", "Salt", "Cinder", "Ivory", "Copper", "Moth", "Hollow", "Quill", "Ember"]
SECOND = ["Courier", "Warden", "Cartographer", "Binder", "Clerk", "Duelist", "Wright", "Signalman", "Diver", "Second Voice",
          "Keeper", "Cantor", "Runner", "Sentinel", "Notary", "Fixer", "Drifter", "Lamplighter", "Herald", "Smith",
          "Envoy", "Scribe", "Ferryman", "Vigil"]
ASSOC = {"1": ["Lantern Office", "Cartographers"], "2": ["Bramble Archive", "Cartographers"], "3": ["Tide Works", "Salt Union"],
         "4": ["Ninth Choir", "Salt Union"]}
IDENTITIES = [  # key, name, team, rank, season, association, forms
    (str(90001 + i), f"{FIRST[i]} {SECOND[i]}", str(i // 6 + 1), 3 - (i * 5) % 3, i % 4, ASSOC[str(i // 6 + 1)][i % 2],
     ("Ward", "Unbound") if i == 2 else ("Surface", "Deep") if i == 15 else None) for i in range(24)]
EGOS = [("90101", "Ember Lantern", "1", "TETH"), ("90102", "Paper Thicket", "2", "HE"), ("90103", "Undertow", "3", "WAW"),
        ("90104", "Last Hymn", "4", "ALEPH"), ("90105", "Signal Fire", "1", "ZAYIN")]


def figure(seed, pose=0.0, size=(300, 420), bg=None, scale=1.0):
    """An original stylized figure: legs, long coat with lapels, head and hair, and a weapon (blade, staff or lantern
    pole) whose angle follows pose (0..1)."""
    r = random.Random(seed)
    w, h = size
    im = Image.new("RGBA", size, bg or (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    coat, trim, skin = r.choice(PALETTE[3:5] + [(40, 36, 44)]), r.choice(PALETTE[:2]), (226, 206, 180)
    hair, weapon, kind = r.choice([(30, 26, 28), (120, 70, 40), (210, 200, 190), PALETTE[0]]), r.choice(PALETTE[1:3]), r.randint(0, 2)
    cx, base, s = w / 2, h - 12 * scale, scale
    d.ellipse([cx - 62 * s, base - 10 * s, cx + 62 * s, base + 8 * s], fill=(0, 0, 0, 90))  # shadow
    for lx in (-16, 16):  # legs
        d.rectangle([cx + lx * s - 7 * s, base - 70 * s, cx + lx * s + 7 * s, base], fill=(28, 24, 26))
    d.polygon([(cx - 52 * s, base - 40 * s), (cx + 52 * s, base - 40 * s), (cx + 30 * s, base - 215 * s), (cx - 30 * s, base - 215 * s)], fill=coat)
    d.polygon([(cx - 30 * s, base - 215 * s), (cx, base - 150 * s), (cx + 30 * s, base - 215 * s)], fill=(236, 228, 212))  # shirt
    d.polygon([(cx - 30 * s, base - 215 * s), (cx - 6 * s, base - 140 * s), (cx - 18 * s, base - 215 * s)], fill=trim)  # lapels
    d.polygon([(cx + 30 * s, base - 215 * s), (cx + 6 * s, base - 140 * s), (cx + 18 * s, base - 215 * s)], fill=trim)
    d.rectangle([cx - 40 * s, base - 120 * s, cx + 40 * s, base - 110 * s], fill=trim)  # belt
    d.ellipse([cx - 25 * s, base - 268 * s, cx + 25 * s, base - 218 * s], fill=skin)
    d.chord([cx - 29 * s, base - 280 * s, cx + 29 * s, base - 232 * s], 160, 380, fill=hair)
    if r.random() < 0.5:  # longer hair
        d.rectangle([cx - 29 * s, base - 252 * s, cx - 20 * s, base - 205 * s], fill=hair)
        d.rectangle([cx + 20 * s, base - 252 * s, cx + 29 * s, base - 205 * s], fill=hair)
    a = math.radians(-120 + 150 * pose)  # the weapon swings with the pose
    sx, sy = cx + 24 * s, base - 165 * s
    ex, ey = sx + math.cos(a) * 160 * s, sy + math.sin(a) * 160 * s
    d.line([(cx + 26 * s, base - 205 * s), (sx, sy)], fill=coat, width=int(15 * s))  # arm
    d.line([(sx, sy), (ex, ey)], fill=weapon, width=int((6 if kind == 0 else 8) * s))
    if kind == 0:  # blade: a guard
        gx, gy = sx + math.cos(a) * 30 * s, sy + math.sin(a) * 30 * s
        d.line([(gx - math.sin(a) * 14 * s, gy + math.cos(a) * 14 * s), (gx + math.sin(a) * 14 * s, gy - math.cos(a) * 14 * s)], fill=trim, width=int(5 * s))
    elif kind == 2:  # lantern pole
        d.ellipse([ex - 13 * s, ey - 13 * s, ex + 13 * s, ey + 13 * s], fill=(240, 190, 90), outline=trim, width=int(3 * s))
    d.ellipse([sx - 8 * s, sy - 8 * s, sx + 8 * s, sy + 8 * s], fill=skin)  # hand
    return im


def card(seed, size=(512, 512)):
    r = random.Random(seed)
    w, h = size
    bg = Image.new("RGBA", size)
    top, bot = r.choice(PALETTE[:2] + PALETTE[5:]), (24, 16, 14)
    for y in range(h):
        k = y / h
        ImageDraw.Draw(bg).line([(0, y), (w, y)], fill=tuple(int(top[i] * (1 - k) * 0.6 + bot[i] * k) for i in range(3)) + (255,))
    d = ImageDraw.Draw(bg)
    for _ in range(4):  # brush strokes
        y0 = r.randint(40, h - 80)
        d.line([(r.randint(-40, 60), y0), (r.randint(w - 60, w + 40), y0 + r.randint(-60, 60))], fill=PALETTE[0] + (150,), width=r.randint(10, 26))
    bg = bg.filter(ImageFilter.GaussianBlur(1.2))
    fig = figure(seed, r.random() * 0.6 + 0.2, size=(360, 500), scale=1.45)
    bg.alpha_composite(fig, (w // 2 - 180, h - 500))
    return bg


def animation(seed, out, forms=None):
    """Actions with frames drawn per pose; S3 gets a detached orbiting part as a layer, and a form parameter if any."""
    out.mkdir(parents=True, exist_ok=True)
    clips = []

    def frames(name, n, dur, pose_fn, scale=1.0):
        fs = []
        for i in range(n):
            f = out / f"{name}_{i}.png"
            figure(seed, pose_fn(i / max(1, n - 1)), scale=scale).save(f)
            fs.append({"t": round(i * dur / n, 3), "file": str(f), "px": 150, "py": 408, "w": 300, "h": 420})
        return fs
    acts = [("Idle", "idle/move", lambda k: 0.3 + 0.05 * math.sin(k * 6.28)), ("Move", "idle/move", lambda k: 0.4),
            ("S1", "skills", lambda k: k), ("S2", "skills", lambda k: 1 - k), ("S3", "skills", lambda k: (k * 2) % 1),
            ("Evade", "defense", lambda k: 0.1), ("Guard", "defense", lambda k: 0.5)]
    for name, group, fn in acts:
        for form in (forms or [None]):
            c = {"name": f"{name} · {form}" if form else name, "action": name, "group": group, "timeline": True,
                 "frames": frames(f"{name}_{form or 'base'}", 12, 1.6, fn, 1.0 if form != (forms or [None, None])[-1] or not forms else 1.12),
                 "variant": form, "variants": list(forms or []), "choice": [form] if form else [],
                 "params": [{"name": "form", "values": list(forms), "basis": "family", "muted": []}] if forms else [],
                 "effects": [], "audio": [], "events": [], "timelines": [f"Demo_{name}_Timeline"]}
            if name == "S3":  # a part animated on its own, placed relative to the body
                orb = out / "orb.png"
                if not orb.exists():
                    o = Image.new("RGBA", (40, 40)); ImageDraw.Draw(o).ellipse([4, 4, 36, 36], fill=PALETTE[0] + (230,), outline=PALETTE[2], width=3); o.save(orb)
                c["layers"] = [{"front": True, "frames": [{"t": round(i * 0.1, 3), "on": True, "file": str(orb), "px": 20, "py": 20, "w": 40, "h": 40,
                                                            "dx": round(120 * math.cos(i / 16 * 6.28), 1), "dy": round(240 + 50 * math.sin(i / 16 * 6.28), 1),
                                                            "sx": 1, "sy": 1} for i in range(16)]}]
                c["effects"] = [{"t": 0.4, "d": 0.6, "target": "Demo/FX_Spark"}]
            clips.append(c)
    (out / "anim.json").write_text(json.dumps({"clips": clips, "partners": []}), encoding="utf-8")
    return out / "anim.json"


def main(dst):
    dst = Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    cat = catalog.Catalog(dst / "catalog.sqlite")
    game, cache = dst / "demo-game", dst / "demo-cache"
    (game / "LimbusCompany_Data").mkdir(parents=True, exist_ok=True)  # empty placeholders: enough for detection
    (game / "LimbusCompany_Data" / "globalgamemanagers").touch()
    (cache / "demo" / "demo").mkdir(parents=True, exist_ok=True)
    (cache / "demo" / "demo" / "__data").touch()
    with cat.lock, cat.db:
        cat.db.execute("INSERT OR REPLACE INTO bundle VALUES (?,?,?,?)", ("demo", 0, 0, "demo"))
    cat.meta("game", str(game))
    cat.meta("demo", "1")  # the backend skips rescans of a demo catalog
    team = dict(TEAMS)
    lab = lambda v: {"en": v, "kr": v, "jp": v}  # noqa: E731
    ids, egos = [], []
    for key, name, t, rank, season, assoc, forms in IDENTITIES:
        e = Entity("identity", key, {"en": name, "kr": name, "jp": name}, (int(t), int(key)),
                   {"sinner": int(t), "rank": rank, "season": season, "motions": {"S1": lab("Opening Cut"), "S2": lab("Counterweight"), "S3": lab("Long Night")}})
        fs = [Facet("sinner", t, lab(team[t])), Facet("season", str(season), lab(f"Season {season}" if season else "Standard")),
              Facet("association", assoc, lab(assoc))]
        ids.append((e, fs))
        d = dst / "previews" / "identity" / key
        for v, tag in (("ut1", f"thumb@{preview.VERSION}"), ("ut3", f"thumb@{preview.VERSION}:ut3")):
            f = d / ("thumb.png" if v == "ut1" else "thumb_ut3.png"); f.parent.mkdir(parents=True, exist_ok=True)
            im = card(int(key) * 7 + (v == "ut3"), (512, 512)); im.thumbnail((256, 256)); im.save(f)
            cat.preview_put("identity", key, tag, str(f), [])
        cat.preview_put("identity", key, f"anim@{preview.VERSION}", str(animation(int(key), d / "anim", forms)), [])
    for key, name, t, risk in EGOS:
        e = Entity("ego", key, {"en": name, "kr": name, "jp": name}, (int(t), int(key)), {"sinner": int(t), "risk": risk})
        egos.append((e, [Facet("sinner", t, lab(team[t])), Facet("risk", risk, lab(risk))]))
        d = dst / "previews" / "ego" / key
        for v, tag in (("ut1", f"thumb@{preview.VERSION}"), ("ut3", f"thumb@{preview.VERSION}:ut3")):
            f = d / ("thumb.png" if v == "ut1" else "thumb_ut3.png"); f.parent.mkdir(parents=True, exist_ok=True)
            im = card(int(key) * 11 + (v == "ut3")); im.thumbnail((256, 256)); im.save(f)
            cat.preview_put("ego", key, tag, str(f), [])
        cat.preview_put("ego", key, f"anim@{preview.VERSION}", str(animation(int(key), d / "anim")), [])
    cat.put_entities("identity", ids)
    cat.put_entities("ego", egos)
    (dst / "config.json").write_text(json.dumps({"game_dir": str(game), "cache_dir": str(cache)}), encoding="utf-8")
    print(f"demo data in {dst}: {len(ids)} identities, {len(egos)} E.G.O")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "demo-data")
