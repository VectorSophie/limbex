"""The app's look comes from the user's own install: a handful of the game's UI sprites and two of its fonts,
copied into <app_dir>/skin on first launch. Never shipped with limbex."""
from pathlib import Path

from . import unity

SPRITES = ("back_frame", "FormationPanel", "FormationPanelBtn", "FormationPanelBtn_hover", "FormationPanelBtn_focused",
           "sub-title", "popup_inner_bg", "checkbox", "icon_check", "tooltip_title", "New_MainUI_PersonalityList_2_39")
FONTS = ("Mikodacs", "Pretendard-Regular", "HigashiOme-Gothic-C-1.3")  # headings, body + Hangul, kana/kanji (JP)


def status(dst):
    d = Path(dst)
    missing = [s for s in SPRITES if not (d / "ui" / f"{s}.png").is_file()]
    missing += [f for f in FONTS if not any((d / "fonts").glob(f"{f}.*"))]
    return {"dir": str(d), "missing": missing}


def extract(cat, dst, progress=None):
    d = Path(dst)
    (d / "ui").mkdir(parents=True, exist_ok=True); (d / "fonts").mkdir(parents=True, exist_ok=True)
    todo = [("Sprite", s) for s in SPRITES] + [("Font", f) for f in FONTS]
    for i, (t, name) in enumerate(todo):
        rows = cat.select(type=t, name_glob=name)
        for b, pid, *_ in rows:
            o = next((x for x in unity.load(b).objects if x.path_id == pid), None)
            if o is None:
                continue
            try:
                if t == "Sprite":
                    unity.read(o, lambda o: o.read().image).save(d / "ui" / f"{name}.png")
                else:
                    data = bytes(o.read().m_FontData)
                    if not data:
                        continue
                    (d / "fonts" / f"{name}{'.otf' if data[:4] == b'OTTO' else '.ttf'}").write_bytes(data)
                break
            except Exception:
                continue
        progress and progress(i + 1, len(todo))
    return status(d)
