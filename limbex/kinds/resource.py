"""Resources: the game's UI sprites people browse, by category, named from localization
(docs/game-data-notes.md#audio-and-ui-text): status-effect icons (Buf/, joined through the static buff table's id / iconId to
Bufs, else BattleKeywords), skill icons and E.G.O gifts (sprite name = id), panic types, profile banners and tickets,
gacha banners (one entry per banner folder), announcers (static announcer imgStr), and loading, chapter and
stage-node art. A sprite nothing names keeps its own name. Item icons mostly don't resolve in the data, so there is
no Items category; fonts are third-party and not exported."""
import os
import re

from . import ContentGroup, Entity, Facet, Job

KIND = "resource"
STATIC = ("buff", "announcer")
LOC_TABLES = ("Bufs", "BattleKeywords", "Skills", "EGOgift", "PanicInfo", "UserBanner", "UserTicket-L", "UserTicket-R",
              "UserTicket-EGOBg", "GachaTitle", "Announcer")
LINES = True  # announcers: their voice lines with subtitles (lines.list)
NAME = {"en": "Resources", "kr": "리소스", "jp": "リソース"}
FACETS = ("category", "event")
CONTENTS = (("images", {"en": "Images", "kr": "이미지", "jp": "画像"}, True),)
CATEGORIES = {  # key: (container glob, labels)
    "status": ("*/Buf/*", ("Status effects", "상태 효과", "状態効果")),
    "skill": ("*/Sprite/SkillIcon/*", ("Skill icons", "스킬 아이콘", "スキルアイコン")),
    "gift": ("*/Sprite/EgoGiftIcon/*", ("E.G.O gifts", "E.G.O 기프트", "E.G.Oギフト")),
    "panic": ("*/Sprite/PanicType/*", ("Panic types", "패닉 유형", "パニックタイプ")),
    "banner": ("*/Sprite/UserInfoBanner/*", ("Profile banners", "프로필 배너", "プロフィールバナー")),
    "ticket": ("*/Sprite/UserInfoTicket_[LR]/*", ("Profile tickets", "프로필 티켓", "プロフィールチケット")),
    "ticket_ego": ("*/Sprite/UserinfoTicket_EGO_Bg/*", ("Ticket backgrounds", "티켓 배경", "チケット背景")),
    "gacha": ("*/Gacha/gacha_*_illust/*", ("Extraction banners", "추출 배너", "抽出バナー")),
    "announcer": ("*/Sprite/BattleAnnouncer/*", ("Announcers", "아나운서", "アナウンサー")),
    "loading": ("*/Sprite/LoadCgThumbnail/*", ("Loading art", "로딩 아트", "ロード画像")),
    "chapter": ("*/Sprite/Chapter/*", ("Chapter art", "챕터 아트", "チャプター画像")),
    "stagenode": ("*/Sprite/StageNodeCG/*", ("Stage art", "스테이지 아트", "ステージ画像")),
    "md_event": ("*/Sprites/MirrorDungeon/Events/*", ("Mirror Dungeon events", "거울 던전 이벤트", "鏡ダンジョンイベント")),
    "sephirah": ("*/Sprite/Sepira/*", ("Sephirah", "세피라", "セフィラ")),
    "schemacraft": ("*/Limtochess/*", ("Schemacraft", "Schemacraft", "Schemacraft")),
    "credits": ("*/Sprite/Credits/*", ("Credits", "크레딧", "クレジット")),
    "tutorial": ("*/Sprite/UI/TutorialUI/*", ("Tutorial screens", "튜토리얼 화면", "チュートリアル画面")),
}
LANGS = ("en", "kr", "jp")


def _name(loc, table, i, field="name"):
    out = {}
    for lang in LANGS:
        t = loc.get(lang, {}).get(table, {})
        e = t.get(i) if i in t else t.get(str(i)) if str(i) in t else t.get(int(i)) if str(i).isdigit() and int(i) in t else None
        if e is None:
            continue
        v = e.get(field)
        if field == "name" and v is None and e.get("levelList"):  # Skills: the first level's name
            v = (e["levelList"][0] or {}).get("name")
        v = " ".join(re.sub(r"<[^>]+>", "", str(v)).split()).strip('"') if v else ""  # the game's rich-text tags
        if v and v.strip("?"):
            out[lang] = v
    return out


def _resolver(static, loc):
    icon_buffs = {}
    for b in static.get("buff", []):
        icon_buffs.setdefault(b.get("iconId") or b.get("id"), []).append(b.get("id"))
    ann = {}
    for a in static.get("announcer", []):
        for s in [a.get("imgStr")] + (a.get("imgStrArray") or []):
            if s:
                ann.setdefault(s.lower(), a.get("id"))  # the data names some sprites in another case (angela / Angela)

    def name(cat, stem, path):
        if cat == "status":
            for i in [stem] + icon_buffs.get(stem, []):
                n = _name(loc, "Bufs", i) or _name(loc, "BattleKeywords", i)
                if n:
                    return n
            return {}
        if cat == "skill":
            return _name(loc, "Skills", stem) if stem.isdigit() else {}
        if cat == "gift":
            return _name(loc, "EGOgift", stem) if stem.isdigit() else {}
        if cat == "panic":
            return _name(loc, "PanicInfo", stem, "panicName") if stem.isdigit() else {}
        m = re.search(r"_(\d+)$", stem)
        if cat == "banner" and m:
            return _name(loc, "UserBanner", m[1])
        if cat == "ticket" and m:
            return _name(loc, "UserTicket-L" if "_L_" in stem else "UserTicket-R", m[1])
        if cat == "ticket_ego" and m:
            return _name(loc, "UserTicket-EGOBg", m[1])
        if cat == "gacha":
            g = re.search(r"/gacha_(\d+)_illust/", path)
            return _name(loc, "GachaTitle", g[1], "content") if g else {}
        if cat == "announcer" and stem.lower() in ann:
            return _name(loc, "Announcer", ann[stem.lower()])
        return {}
    return name


def entities(static, loc, cat=None):
    if cat is None:
        return []
    name, groups = _resolver(static, loc), {}
    for c, (glob, _) in CATEGORIES.items():
        for b, pid, t, stem, path in cat.select(type="Sprite", container_glob=glob):
            if c == "gacha":  # one entry per banner: its banner_<lang>, typo and illustration sprites together
                g = re.search(r"/gacha_(\d+)_illust/", path)
                key = f"gacha/{g[1]}" if g else f"gacha/{stem}"
            elif c == "announcer":
                key = "announcer/" + re.sub(r"_\d+$", "", stem)  # one entry per announcer: its numbered images
            else:
                key = f"{c}/{stem}"
            e = groups.setdefault(key, {"category": c, "sprites": [], "path": path, "stem": stem})
            e["sprites"].append([b, pid, stem])
    ann = {}
    for a in static.get("announcer", []):
        for s in [a.get("imgStr")] + (a.get("imgStrArray") or []):
            if s:
                ann.setdefault(s.lower(), a.get("id"))
    out = []
    for key, d in groups.items():
        if d["category"] == "announcer" and d["stem"].lower() in ann:
            d["announcer_id"] = ann[d["stem"].lower()]
        n = name(d["category"], d["stem"], d["path"])
        n = {k: v.replace("\n", " ") for k, v in n.items()} if n else {"en": key.split("/", 1)[1].replace("_", " ")}
        num = re.match(r"\d+", key.split("/", 1)[1])
        out.append(Entity(KIND, key, n, (list(CATEGORIES).index(d["category"]), int(num[0]) if num else 0, key), d))
    return out


def facets(e):
    lab = CATEGORIES[e.data["category"]][1]
    return [Facet("category", e.data["category"], dict(zip(LANGS, lab)))]


def contents(e, counts):
    return [ContentGroup(n, lab, counts.get(n, 0), default) for n, lab, default in CONTENTS]


def folder(e, options):
    return {"flat": "."}.get(options.layout, "Resources")


def thumb_source(db, e, variant="ut1"):
    s = sorted(e.data["sprites"], key=lambda x: (not x[2].startswith("banner_en"), x[2]))
    return (s[0][0], s[0][1]) if s else None


def anim_source(db, e):
    return None


def plan(db, e, options):
    from ..export import ascii_name
    items = {}
    for b, pid, _ in e.data["sprites"]:
        items.setdefault(b, []).append(pid)
    sub = f"{ascii_name(CATEGORIES[e.data['category']][1][0])}/{ascii_name(e.names.get('en', e.key))}_{e.key.split('/', 1)[1]}"
    return [Job(b, b, os.path.getsize(b) if os.path.exists(b) else 0, "limbex.kinds.story:export_items",
                {"bundle": b, "pids": pids, "folder": sub, "out": None, "want": None, "png": "fast"}, db.dep_bytes(b))
            for b, pids in items.items()]
