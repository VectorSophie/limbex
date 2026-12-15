"""Build the private data pack the three GUI prototypes read (never committed; written outside the repo).
python -I prototypes/prep_data.py <limbex-out> <game dir> <pack dir>
pack/
  identities.tsv  one row per identity: names (en/kr), season, associations, keywords, counts
  assets.tsv      every exported file of those identities: kind, path, thumbnail, size
  frames.tsv      battle animation timelines decoded from the AnimationClips: clip, time, sprite png, pivot
  all.tsv         every sprite in the game index (224k rows) for the big-list scroll test
  thumbs/ anim/   128px thumbnails / the sprites the clips reference, with pivots
  ownership.tsv   clip-referenced sprites vs what the current exporter put in poses/ (correctness check)
"""
import hashlib
import json
import os
import re
import struct
import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image  # noqa: E402

from limbex import identities, unity  # noqa: E402
from limbex.sinners import SINNERS  # noqa: E402

OUT, GAME, PACK = (Path(a) for a in sys.argv[1:4])
LOC = GAME / "LimbusCompany_Data/Assets/Resources_moved/Localize"
T = 128


def loc(lang, stem):
    """{id: entry} from every <LANG>_<stem>*.json (the game splits tables per update)."""
    out = {}
    for f in sorted((LOC / lang).glob(f"{lang.upper()}_{stem}*.json")):
        try:
            for x in json.loads(f.read_text(encoding="utf-8-sig")).get("dataList", []):
                out[x["id"]] = x
        except (ValueError, KeyError):
            pass
    return out


def static(rows, folder):
    want = {}
    for b, pid, t, n, c in rows:
        if t == "TextAsset" and f"/static-data/{folder}/" in c:
            want.setdefault(b, set()).add(pid)
    out = []
    for b, pids in want.items():
        for o in unity.load(b).objects:
            if o.path_id in pids:
                s = o.read().m_Script
                try:
                    d = json.loads(s if isinstance(s, str) else s.decode("utf-8-sig"))
                except ValueError:
                    continue
                out += d.get("list", []) if isinstance(d, dict) else []
    return out


def clip_frames(clip):
    """Sprite-swap timeline of a compiled AnimationClip: [(time, sprite pptr, renderer path hash)]."""
    tt = clip.read_typetree()
    b = tt["m_ClipBindingConstant"]
    sc = tt["m_MuscleClip"]["m_Clip"]["data"]["m_StreamedClip"]
    pptr = [g for g in b["genericBindings"] if g["isPPtrCurve"] and g["typeID"] == 212 and g["attribute"] == 0]
    if not pptr:
        return []
    raw = struct.pack(f"<{len(sc['data'])}I", *sc["data"])
    first = sc.get("curveCount", 0)  # discrete curves come after the continuous streamed ones
    i, out, mapping = 0, [], b["pptrCurveMapping"]
    while i + 8 <= len(raw):
        t, n = struct.unpack_from("<fI", raw, i); i += 8
        for _ in range(n):
            idx, _a, _b, _c, v = struct.unpack_from("<I4f", raw, i); i += 20
            j = idx - first
            if 0 <= j < len(pptr) and t > -1e30 and t != float("inf") and 0 <= int(v) < len(mapping):
                out.append((max(t, 0.0), mapping[int(v)], pptr[j]["path"]))
    return out


def anim_job(job):
    """Decode every clip the identity's prefab reaches; save the referenced sprites with their pivots."""
    env = unity.load(job["bundle"])
    root = next((o for o in env.objects if o.type.name == "GameObject" and o.peek_name() == job["root"]), None)
    if root is None:
        return job["id"], [], set()
    reached = identities._reachable(root)
    frames, used = [], set()
    d = PACK / "anim" / job["id"]
    d.mkdir(parents=True, exist_ok=True)
    for o in reached.values():
        if o.type.name != "AnimationClip":
            continue
        try:
            fr = clip_frames(o)
        except Exception:
            continue
        layers = {}
        for t, p, path in fr:
            layers.setdefault(path, []).append((t, p))
        if not layers:
            continue
        main = max(layers.values(), key=lambda v: len({x[1]["m_PathID"] for x in v}))  # body renderer
        name = o.peek_name()
        for t, p in sorted(main, key=lambda x: x[0]):
            s = identities._target(o, p["m_FileID"], p["m_PathID"])
            if s is None:
                frames.append((job["id"], name, t, "", 0, 0, 0, 0)); continue
            sd = s.read()
            f = d / f"{s.path_id & 0xffffffffffff:x}.png"
            if not f.exists():
                try:
                    sd.image.save(f, compress_level=1)
                except Exception:
                    frames.append((job["id"], name, t, "", 0, 0, 0, 0)); continue
            w, h = sd.m_Rect.width, sd.m_Rect.height
            frames.append((job["id"], name, round(t, 4), str(f.relative_to(PACK)),
                           round(sd.m_Pivot.x * w, 1), round((1 - sd.m_Pivot.y) * h, 1), int(w), int(h)))
            used.add(s.peek_name())
    return job["id"], frames, used


def thumb(src):
    h = hashlib.sha1(src.encode()).hexdigest()[:16]
    dst = PACK / "thumbs" / f"{h}.png"
    try:
        with Image.open(src) as im:
            w, hh = im.size
            if not dst.exists():
                im.thumbnail((T, T)); im.save(dst, compress_level=1)
        return src, str(dst.relative_to(PACK)), w, hh
    except Exception:
        return src, "", 0, 0


def main():
    (PACK / "thumbs").mkdir(parents=True, exist_ok=True)
    idx = OUT / ".index"
    rows = [l.rstrip("\n").split("\t") for l in open(idx / "assets.tsv", encoding="utf-8")]
    rows = [(r[0], int(r[1]), r[2], r[3], r[4]) for r in rows if len(r) == 5]
    unity.set_unity_version(GAME / "LimbusCompany_Data")
    cab = json.load(open(idx / "cabs.json"))
    unity.use_cab_map(cab, unity.UnityPy.config.FALLBACK_UNITY_VERSION)

    meta = {x["id"]: x for x in static(rows, "personality")}
    en, kr = loc("en", "Personalities"), loc("kr", "Personalities")
    assoc = {**{k: v["content"] for k, v in loc("en", "AssociationName").items()}}
    akr = {k: v["content"] for k, v in loc("kr", "AssociationName").items()}
    kw = {k: v.get("content") or v.get("name") for k, v in loc("en", "UnitKeyword").items()}
    kwkr = {k: v.get("content") or v.get("name") for k, v in loc("kr", "UnitKeyword").items()}
    seasons = {k: v.get("title") or v.get("content") for k, v in loc("en", "SeasonTitle").items()}
    def plain(t):  # Unity rich text -> plain; <s> marks retired keywords
        return re.sub(r"<[^>]*>", "", t or "") + (" (legacy)" if "<s>" in (t or "") else "")
    with open(PACK / "labels.tsv", "w", encoding="utf-8") as f:  # for the C prototype: key, en, kr
        for k in sorted(set(kw) | {f"associationName_{x[len('associationName_'):]}" for x in assoc}):
            key = k.split("_", 1)[1]
            f.write(f"{key}\t{plain(kw.get(k) or assoc.get(k))}\t{plain(kwkr.get(k) or akr.get(k))}\n")
    json.dump({"assoc_en": assoc, "assoc_kr": akr, "kw_en": kw, "kw_kr": kwkr, "season_en": seasons},
              open(PACK / "labels.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)

    jobs, idrows, files = [], [], []
    for s in SINNERS:
        sd = OUT / s.name.replace(" ", "") / "identities"
        if not sd.is_dir():
            continue
        for j in identities.plan(rows, s):
            folder = sd / j["folder"]
            if not folder.is_dir():
                continue
            jobs.append(j)
            m, e, k = meta.get(int(j["id"]), {}), en.get(int(j["id"]), {}), kr.get(int(j["id"]), {})
            counts = {}
            for kind in ("poses", "skill_icons", "portraits", "fx", "spine", "other", "clips"):
                fs = sorted((folder / kind).glob("*")) if (folder / kind).is_dir() else []
                counts[kind] = len(fs)
                files += [(j["id"], kind, f) for f in fs if f.suffix == ".png"]
            idrows.append([j["id"], s.nn, s.name, s.speaker, (e.get("title") or "").replace("\n", " "),
                           (k.get("title") or "").replace("\n", " "), m.get("rank", ""), m.get("season", ""),
                           ",".join(m.get("associationList") or []), ",".join(m.get("unitKeywordList") or []),
                           str(folder), *[counts[x] for x in ("poses", "skill_icons", "portraits", "fx", "spine", "other")]])
    print(len(idrows), "identities,", len(files), "images", flush=True)

    with Pool(32) as p:
        th = dict((a, (b, c, d)) for a, b, c, d in p.imap_unordered(thumb, [str(f) for _, _, f in files], chunksize=64))
    with open(PACK / "assets.tsv", "w", encoding="utf-8") as f:
        for iid, kind, path in files:
            t, w, h = th[str(path)]
            f.write(f"{iid}\t{kind}\t{path.stem}\t{path}\t{t}\t{w}\t{h}\t{path.stat().st_size}\n")

    portrait = {}
    for iid, kind, path in files:  # card image: the identity art, else first pose
        if kind == "portraits" and path.stem.endswith("_normal"):
            portrait[iid] = th[str(path)][0]
    for iid, kind, path in files:
        if kind == "poses":
            portrait.setdefault(iid, th[str(path)][0])
    with open(PACK / "identities.tsv", "w", encoding="utf-8") as f:
        f.write("id\tnn\tsinner\tsinner_kr\ttitle\ttitle_kr\trank\tseason\tassoc\tkeywords\tfolder\tposes\ticons\tportraits\tfx\tspine\tother\tthumb\n")
        for r in idrows:
            f.write("\t".join(map(str, r + [portrait.get(r[0], "")])) + "\n")

    with Pool(32, initializer=unity.use_cab_map, initargs=(cab, unity.UnityPy.config.FALLBACK_UNITY_VERSION)) as p:
        res = p.map(anim_job, jobs, chunksize=1)
    with open(PACK / "frames.tsv", "w", encoding="utf-8") as f, open(PACK / "ownership.tsv", "w", encoding="utf-8") as o:
        o.write("id\tclip_sprites\tin_poses\tclip_only\tposes_only\tclip_only_names\n")
        for iid, frames, used in sorted(res, key=lambda r: r[0]):
            for fr in frames:
                f.write("\t".join(map(str, fr)) + "\n")
            folder = next(r[10] for r in idrows if r[0] == iid)
            poses = {re.sub(r"_-?\d{6,}$", "", p.stem) for p in Path(folder, "poses").glob("*.png")}
            o.write(f"{iid}\t{len(used)}\t{len(used & poses)}\t{len(used - poses)}\t{len(poses - used)}\t"
                    f"{','.join(sorted(used - poses))[:300]}\n")

    with open(PACK / "all.tsv", "w", encoding="utf-8") as f:
        for b, pid, t, n, c in rows:
            if t in ("Sprite", "Texture2D"):
                f.write(f"{n}\t{t}\t{c}\t{Path(b).parent.name[:8]}\t{pid}\n")
    print("done", flush=True)


if __name__ == "__main__":
    main()
