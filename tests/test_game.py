"""Against your own install only (never in CI or Git): pytest -m game, with LIMBEX_GAME / LIMBEX_CACHE set."""
import os
import time

import pytest

from conftest import CACHE, GAME

pytestmark = pytest.mark.game


def test_catalog_identities(game_catalog):
    ids = game_catalog.query("identity", {})
    assert len(ids) >= 199
    e = game_catalog.entity("identity", "10813")
    assert e["names"]["kr"] and e["data"]["sinner"] == 8
    assert {"facet": "association", "value": "JEONG_OFFICE"} in [{k: f[k] for k in ("facet", "value")} for f in e["facets"]]
    assert [r["key"] for r in game_catalog.query("identity", {"sinner": ["8"]})][0].startswith("108")


def test_catalog_warm_rescan_is_fast(game_catalog):
    t = time.time()
    r = game_catalog.scan(CACHE, GAME, procs=os.cpu_count() or 2)
    assert r["changed"] == 0 and time.time() - t < 3


def test_skin_extract_finds_all(game_catalog, tmp_path):
    from limbex import skin
    r = skin.extract(game_catalog, tmp_path)
    assert r["missing"] == []
    assert (tmp_path / "ui" / "tooltip_title.png").is_file() and (tmp_path / "fonts" / "Mikodacs.otf").is_file()
    assert [f for f in (tmp_path / "fonts").iterdir() if f.stem == "HigashiOme-Gothic-C-1.3"]


def test_thumb_10813(game_catalog, tmp_path):
    from PIL import Image
    from limbex import preview
    f = preview.thumb(game_catalog, "identity", "10813", tmp_path)
    assert f and max(Image.open(f).size) <= 256
    assert preview.thumb(game_catalog, "identity", "10813", tmp_path) == f  # cached


def test_anim_10813_s3_has_12_frames(game_catalog, tmp_path):
    from limbex import preview
    a = preview.anim(game_catalog, "identity", "10813", tmp_path)
    s3 = next(c for c in a["clips"] if c["name"].endswith("_S3"))
    assert len(s3["frames"]) == 12 and all(os.path.exists(f["file"]) for f in s3["frames"] if f["file"])
    assert a["clips"][0]["name"].endswith("Default")


# ── export regressions (real files, real ownership)
CASES = ["10813", "10513", "10715", "10713", "10717", "10816", "10801", "10701", "10814", "10716"]


def _export(cat, keys, out, **opts):
    from limbex import export, unity
    from limbex.backend import scheduler
    from limbex.backend.lifetime import worker_init
    s = scheduler.Scheduler(min(16, os.cpu_count() or 2), scheduler.default_budget(), {}, initializer=worker_init,
                            initargs=(unity.use_cab_map, (cat.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
    conv = None
    if opts.get("formats", "original") != "original":
        from limbex import spine
        conv = spine.find_converter()
    r = export.run(cat, [{"kind": "identity", "key": k} for k in keys], export.Options(**opts), out, s, None, lambda: False, "t", conv)
    import json
    return r, json.loads((out / "limbex-manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def cases(game_catalog, tmp_path_factory):
    out = tmp_path_factory.mktemp("cases")
    r, man = _export(game_catalog, CASES, out, formats="both")
    return out, r, {it["key"]: it["files"] for it in man["items"]}


def _clip_ids(cat, key):
    """Path ids of every sprite the identity's animation clips show, split (body, partner)."""
    from limbex import identities, kinds, preview, unity
    e = kinds.load(cat, "identity", key)
    b, pid = kinds.get("identity").anim_source(cat, e)
    root = next(o for o in unity.load(b).objects if o.path_id == pid)
    body, partner = identities._clip_sprites(identities._reachable(root))
    return {k[1] for k in body}, {k[1] for k in partner}


def test_cases_export_without_failures(cases):
    _, r, files = cases
    assert not r["failed"] and set(files) == set(CASES)


@pytest.mark.parametrize("key", CASES)
def test_every_clip_sprite_exported(game_catalog, cases, key):
    _, _, files = cases
    body, partner = _clip_ids(game_catalog, key)
    owned = {f["path_id"] for f in files[key] if f["role"] == "owns"}
    refd = {f["path_id"] for f in files[key] if f["role"] == "references"}
    assert body <= owned, f"{len(body - owned)} body sprites not exported as owned"
    assert partner <= owned | refd


def test_hanafuda_partner_is_references(game_catalog, cases):
    out, _, files = cases
    refs = [f for f in files["10813"] if f["role"] == "references" and "/other/" in f["path"]]
    assert refs, "Hanafuda's partner sprites should be exported as references under other/"


def test_wcorp_heathcliff_frames_owned(game_catalog, cases):
    _, _, files = cases
    body, _ = _clip_ids(game_catalog, "10713")
    poses = {f["path_id"] for f in files["10713"] if "/poses/" in f["path"]}
    assert body <= poses and len(poses) >= 25


def test_ricardo_has_poses(cases):
    _, _, files = cases
    assert sum("/poses/" in f["path"] for f in files["10715"]) > 10


def test_base_does_not_leak(cases):
    """No two identities own the same physical sprite (the old bug: Base's sheet pulled into others)."""
    _, _, files = cases
    seen, dup = {}, []
    for k, fs in files.items():
        for f in fs:
            if f["role"] == "owns" and f["bundle"]:
                key = (f["bundle"], f["path_id"])
                if key in seen and seen[key] != k:
                    dup.append((seen[key], k, f["path"]))
                seen[key] = k
    assert not dup, dup[:5]


def test_atlas_pages_exist(cases):
    import glob, re
    out, _, _ = cases
    missing = []
    for a in glob.glob(str(out / "**" / "*.atlas"), recursive=True):
        for pg in re.findall(r"^(\S+)\.png\s*$", open(a, errors="replace").read(), re.M):
            if not os.path.exists(os.path.join(os.path.dirname(a), pg + ".png")):
                missing.append((a, pg))
    assert not missing, missing[:5]


def test_every_skel_reads_back(cases):
    """Every Spine skeleton .json has a verified .skel beside it (convert_tree deletes ones that don't read back)."""
    import glob, json as js
    out, _, _ = cases
    jsons = [j for j in glob.glob(str(out / "**" / "spine" / "*.json"), recursive=True) if "skeleton" in js.load(open(j, encoding="utf-8-sig"))]
    assert jsons and all(os.path.exists(j[:-5] + ".skel") for j in jsons), [j for j in jsons if not os.path.exists(j[:-5] + ".skel")][:5]


def test_cutin_by_reference_ishmael_2080121(game_catalog, tmp_path):
    from limbex import extras, identities
    from limbex.sinners import pick
    rows = game_catalog.select(container_glob="*/SkillViewEGO_2080121(Clone).*")
    b = rows[0][0]
    n = extras.export_whole((b, "ego/cutins/SkillViewEGO_2080121(Clone)"), str(tmp_path))
    files = [f for _, _, fs in os.walk(tmp_path) for f in fs]
    assert n.get("whole_bundle_fallback", 0) == 0 and len(files) == 26
    assert not any("Vergilius" in f or "Pinky" in f for f in files)


def test_all_identities_have_poses(game_catalog, tmp_path):
    keys = [r["key"] for r in game_catalog.query("identity", {})]
    r, man = _export(game_catalog, keys, tmp_path, contents={"identity": ["poses"]})
    no_poses = [it["key"] for it in man["items"] if not any("/poses/" in f["path"] for f in it["files"])]
    assert not r["failed"] and len(man["items"]) == len(keys) and not no_poses, (r["failed"][:3], no_poses)


def test_vgmstream_s3_3_matches_253_streams():
    from limbex import deps, paths, voice
    if not deps.vgmstream():
        pytest.skip("vgmstream-cli not installed")
    bank = next(p for d in paths.bank_dirs(GAME) for p in __import__("pathlib").Path(d).glob("Voice_Default_S3_3.assets.bank"))
    names = voice.list_bank(str(bank))
    assert len(names) == 253 and all(names)


def test_vgmstream_decode_one(tmp_path):
    import wave
    from limbex import deps, paths, voice
    if not deps.vgmstream():
        pytest.skip("vgmstream-cli not installed")
    bank = next(p for d in paths.bank_dirs(GAME) for p in __import__("pathlib").Path(d).glob("Voice_Default_S3_3.assets.bank"))
    voice.decode(str(bank), 1, str(tmp_path / "a.wav"))
    w = wave.open(str(tmp_path / "a.wav"))
    assert w.getnframes() > 1000 and 8000 <= w.getframerate() <= 96000  # voice banks use 28 kHz too


RIGS = ["10808", "10106", "10208", "10201"]  # Ahab back hair; WCorp Yi Sang 3 layers; same-name atlas; different start anims


def test_layered_rigs_combine_into_one_skeleton(game_catalog, tmp_path):
    """The game stacks several skeletons per character; each same-space rig becomes one complete skeleton (the
    default, main layer's name) with every layer's slots in the game's draw order; the layers stay in layers/."""
    import json as js
    _, man = _export(game_catalog, RIGS, tmp_path, formats="both")
    rigs_ = {it["key"]: [f for f in it["files"] if f["path"].endswith(".rig.json")] for it in man["items"]}
    assert all(rigs_[k] for k in RIGS), rigs_
    for k in RIGS:
        for f in rigs_[k]:
            rj = tmp_path / f["path"]; here = rj.parent
            rig = js.loads(rj.read_text(encoding="utf-8"))
            assert rig["combined"], (k, rig.get("why"))
            comb = js.loads((here / rig["combined"]["skeleton"]).read_text(encoding="utf-8"))
            names = [s["name"] for s in comb["slots"]]
            at = 0
            for lay in [l for l in rig["layers"] if l["active"]]:
                own = [s["name"] for s in js.loads((here / lay["skeleton"]).read_text(encoding="utf-8-sig"))["slots"]]
                tag = "@" + os.path.basename(lay["skeleton"])[:-5]
                idx = [names.index(n if n in names and n + tag not in names else n + tag) for n in own]
                assert idx == sorted(idx) and idx[0] >= at, (k, lay["skeleton"])  # back layers draw first
                at = idx[-1]
            assert (here / rig["combined"]["skeleton"]).with_suffix(".skel").exists()
            if rig["combined"]["animation"]:
                assert rig["combined"]["animation"] in comb["animations"]
    ahab = next(f for f in rigs_["10808"])
    sp = (tmp_path / ahab["path"]).parent
    d = js.loads((sp / "Ahab_ism.json").read_text(encoding="utf-8"))  # the default skeleton has her back hair
    assert [s["name"] for s in d["slots"]][0] == "22" and (sp / "Ahab_ism.skel").exists()
    assert (sp / "layers" / "Ahab_ism_backhair.json").exists() and (sp / "layers" / "Ahab_ism_backhair.skel").exists()
    import collections
    paths = [f["path"] for it in man["items"] for f in it["files"]]
    assert len(paths) == len(set(paths)), [p for p, n in collections.Counter(paths).items() if n > 1][:5]
    folded = collections.Counter(p.casefold() for p in paths)
    assert all(n == 1 for n in folded.values()), [p for p, n in folded.items() if n > 1][:5]


def test_header_scan_matches_full_scan_on_a_sample(game_catalog):
    """The metadata-only scan gives exactly the full scan's rows, cabs and deps (incl. the biggest bundles)."""
    import random
    from limbex import index
    rows = game_catalog.db.execute("SELECT path, size FROM bundle ORDER BY size DESC").fetchall()
    random.seed(7)
    sample = [p for p, _ in rows[:3]] + random.sample([p for p, _ in rows[3:]], 25)
    from limbex import bundlehead
    for p in sample:
        bundlehead.load(p)  # supported: the comparison below isn't the fallback against itself
        assert index._scan(p, lazy=True) == index._scan(p, lazy=False), p


def test_header_scan_refuses_damaged_bundles(game_catalog, tmp_path):
    """Truncated or corrupted copies of a real bundle: Unsupported (then the full loader decides), never a hang,
    a crash or wrong rows."""
    from limbex import bundlehead, index
    p = game_catalog.db.execute("SELECT path FROM bundle WHERE size BETWEEN 2e6 AND 5e6 LIMIT 1").fetchone()[0]
    data = open(p, "rb").read()
    good = index._scan(p, lazy=False)[0]
    cases = {"empty": b"", "header": data[:40], "half": data[:len(data) // 2], "lastbyte": data[:-1],
             "garbage": b"UnityFS\0" + bytes(range(256)) * 8, "flipped": data[:200] + bytes(b ^ 0xFF for b in data[200:4200]) + data[4200:]}
    for name, b in cases.items():
        f = tmp_path / name; f.write_bytes(b)
        try:
            env = bundlehead.load(str(f))
        except bundlehead.Unsupported:
            continue
        rows = index._scan(str(f))[0]
        assert [r[1:] for r in rows] == [r[1:] for r in good] or rows[0][2] == "ERROR", name
