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
CASES = ["10813", "10513", "10715", "10713", "10717", "10816", "10801", "10802", "10701", "10814", "10716", "10808"]


def _export(cat, keys, out, kind="identity", **opts):
    from limbex import export, unity
    from limbex.backend import scheduler
    from limbex.backend.lifetime import worker_init
    s = scheduler.Scheduler(min(16, os.cpu_count() or 2), scheduler.default_budget(), {}, initializer=worker_init,
                            initargs=(unity.use_cab_map, (cat.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
    conv = None
    if opts.get("formats", "original") != "original":
        from limbex import spine
        conv = spine.find_converter()
    r = export.run(cat, [{"kind": kind, "key": k} for k in keys], export.Options(**opts), out, s, None, lambda: False, "t", conv)
    import json
    return r, json.loads((out / "limbex-manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def cases(game_catalog, tmp_path_factory):
    out = tmp_path_factory.mktemp("cases")
    r, man = _export(game_catalog, CASES, out, formats="both")
    return out, r, {it["key"]: it["files"] for it in man["items"]}


def _clip_use(cat, key):
    """{sprite path_id: (sprite name, sheet name, {clip names})} over every clip her prefab reaches."""
    from limbex import identities, kinds, unity
    e = kinds.load(cat, "identity", key)
    j = kinds.get("identity").plan(cat, e, None)[0].args["job"]
    root = next(o for o in unity.load(j["bundle"]).objects if o.type.name == "GameObject" and o.peek_name() == j["root"])
    return {k[1]: (o.peek_name(), identities._sheet(o)[1], clips) for k, (o, clips) in identities._clip_use(identities._reachable(root)).items()}


@pytest.fixture(scope="module")
def with_partners(game_catalog, tmp_path_factory):
    out = tmp_path_factory.mktemp("partners")
    r, man = _export(game_catalog, ["10813", "10808"], out)
    return {it["key"]: it["files"] for it in man["items"]}


@pytest.mark.parametrize("key", CASES)
def test_every_clip_sprite_exported(game_catalog, cases, key):
    """Everything her animations show is exported with the default contents, other characters' art included."""
    _, _, files = cases
    got = {f["path_id"] for f in files[key]}
    missing = [v[:2] for p, v in _clip_use(game_catalog, key).items() if p not in got]
    assert not missing, missing[:5]


def test_hanafuda_clips_named_after_meursault_draw_her_and_stay_in_her_poses(game_catalog, with_partners):
    """10813's S1/S2 clips are named Meursault_Cassetti_* but draw Ishmael herself: a beta tester found a
    poses/Meursault folder full of Ishmael. Her curated entry names "Cassetti" as hers."""
    named = {pid for pid, (_, _, clips) in _clip_use(game_catalog, "10813").items() if all(c.startswith("Meursault") for c in clips)}
    assert len(named) >= 10
    got = {f["path_id"]: f for f in with_partners["10813"]}
    assert named <= set(got) and all(got[p]["role"] == "owns" for p in named)
    assert not [f["path"] for f in with_partners["10813"] if "/Meursault/" in f["path"]]


def test_other_characters_in_her_animation_are_always_included(game_catalog, tmp_path):
    """10613 Jiaqiu Hong Lu's skills draw Heishou Si Meursault: exported with her, in his own folder."""
    r, man = _export(game_catalog, ["10613"], tmp_path)
    his = [f for f in man["items"][0]["files"] if f.get("role") == "other_character"]
    assert len(his) >= 20 and all(f["character"]["en"] == "Meursault" and "/poses/Meursault/" in f["path"] for f in his)


def test_pequod_pins_belong_to_kromer(game_catalog, with_partners):
    pins = {pid for pid, (_, sheet, _) in _clip_use(game_catalog, "10808").items() if sheet == "CromerS5_SDAtlas"}
    got = {f["path_id"]: f for f in with_partners["10808"]}
    assert pins and all(got[p]["role"] == "other_character" and got[p]["character"]["en"] == "Kromer" and "/poses/Kromer/" in got[p]["path"] for p in pins)
    own = {pid for pid, (_, sheet, _) in _clip_use(game_catalog, "10808").items() if sheet == "10808_Ishmael_Ahab_SDAtlas"}
    assert all(got[p]["role"] == "owns" for p in own)


def test_heathcliff_effect_frames_are_his(game_catalog, cases):
    """10701's *_e effect frames on his S1-S3 sheets are his (they're drawn on an effect renderer, not his body)."""
    _, _, files = cases
    use = _clip_use(game_catalog, "10701")
    got = {f["path_id"]: f for f in files["10701"]}
    fx = [pid for pid, (name, sheet, _) in use.items() if name.endswith("_e") and sheet in ("S1", "S2", "S3")]
    assert fx and all(got[p]["role"] == "owns" for p in fx)


def test_identities_sharing_a_bundle_own_disjoint_assets(cases):
    _, _, files = cases
    a = {(f["bundle"], f["path_id"]) for f in files["10801"] if f["role"] == "owns"}
    b = {(f["bundle"], f["path_id"]) for f in files["10802"] if f["role"] == "owns"}
    assert a and b and not a & b, sorted(a & b)[:5]
    both = {(f["bundle"], f["path_id"]) for f in files["10801"] if f["role"] == "shared"} & \
        {(f["bundle"], f["path_id"]) for f in files["10802"] if f["role"] == "shared"}
    assert both, "assets both models use (the Base dead pose) are exported with each, as shared"


def test_partner_names_are_known_before_export(game_catalog, tmp_path):
    """Selecting an identity (its animation preview) names its partners, so the toggle can show them."""
    from limbex import preview
    names = lambda k: [p["en"] for p in preview.anim(game_catalog, "identity", k, tmp_path)["partners"]]
    assert names("10813") == [] and names("10613") == ["Meursault"] and names("10808") == ["Kromer"] and names("10701") == []  # 10813: her Cassetti clips draw her


def test_wcorp_heathcliff_frames_owned(game_catalog, cases):
    _, _, files = cases
    body = set(_clip_use(game_catalog, "10713"))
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
    jsons = [j for j in glob.glob(str(out / "**" / "spine" / "**" / "*.json"), recursive=True) if "skeleton" in js.load(open(j, encoding="utf-8-sig"))]
    assert jsons and all(os.path.exists(j[:-5] + ".skel") for j in jsons), [j for j in jsons if not os.path.exists(j[:-5] + ".skel")][:5]


def test_cutin_by_reference_ishmael_2080121(game_catalog, tmp_path):
    from limbex import extras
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


RIGS = ["10808", "10106", "10208", "10202"]  # Ahab back hair; WCorp Yi Sang 3 layers; same-name atlas; different start anims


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


def test_previews_draw_every_layer_the_clip_animates(game_catalog, tmp_path):
    """LCB Heathcliff's skill clips also drive an effect renderer above his body: the preview carries it, placed
    from the prefab's transforms and the clip's curves, and shown only while the clip enables it."""
    from limbex import preview
    clips = preview.anim(game_catalog, "identity", "10701", tmp_path)["clips"]
    shown = [(c["name"], f) for c in clips for l in c.get("layers", []) for f in l["frames"] if f["on"] and f["file"]]
    assert shown, [c["name"] for c in clips]
    assert all(abs(f["dx"]) < 1000 and abs(f["dy"]) < 1000 for _, f in shown)  # near the body, in its pixels
    assert len({(f["dx"], f["dy"]) for _, f in shown}) > 3  # the clip moves it
    assert any(not f["on"] for c in clips for l in c.get("layers", []) for f in l["frames"])  # hidden part of the time


def test_alternate_skeletons_are_not_combined(game_catalog, tmp_path):
    """11202 Liu Gregor keeps three skeletons with their renderers off: states the game switches between."""
    import json as js
    _, man = _export(game_catalog, ["11202"], tmp_path, contents={"identity": ["spine"]})
    rigs_ = [js.loads((tmp_path / f["path"]).read_text(encoding="utf-8")) for it in man["items"] for f in it["files"] if f["path"].endswith(".rig.json")]
    assert rigs_ and all(not r["combined"] and "switches" in r["why"] for r in rigs_)


def test_hanafuda_skeletons_each_have_their_complete_atlas(game_catalog, tmp_path):
    """The StS2 report: the illustration skeleton (back_hair, belt1-3) opened with the SD idle atlas (backhair)."""
    from limbex import spine
    _export(game_catalog, ["10813"], tmp_path, contents={"identity": ["spine"]})
    sp = next(tmp_path.rglob("10813_*/spine"))
    assert (sp / "illustration" / "hanafuda_ishmael.json").exists() and (sp / "sd" / "hanafuda_ishmael_idle.json").exists()
    sp, sd = sp / "illustration", sp / "sd"
    assert spine.check(str(tmp_path)) == []
    assert "belt1" in (sp / "hanafuda_ishmael.atlas").read_text(encoding="utf-8") and "belt1" not in (sd / "hanafuda_ishmael_idle.atlas").read_text(encoding="utf-8")


def test_sd_and_illustration_spine_are_picked_separately(game_catalog, tmp_path):
    _export(game_catalog, ["10813"], tmp_path / "sd", contents={"identity": ["spine_sd"]})
    _export(game_catalog, ["10813"], tmp_path / "old", contents={"identity": ["spine"]})  # a preset from before the split
    assert list((tmp_path / "sd").rglob("sd/hanafuda_ishmael_idle.json")) and not list((tmp_path / "sd").rglob("illustration"))
    assert list((tmp_path / "old").rglob("sd/*.json")) and list((tmp_path / "old").rglob("illustration/*.json"))


def test_skill_timelines_are_exported_as_data(game_catalog, tmp_path):
    """Ahab S3 hit 1: body clip, the SKL3_1_Piercing effect object switched on, voice line, camera tracks."""
    import json as js
    _, man = _export(game_catalog, ["10808"], tmp_path, contents={"identity": ["raw"]})  # timelines: raw game data, opt-in since 0.5.2
    (f,) = [f for it in man["items"] for f in it["files"] if f["path"].endswith("timelines/Ishmael_Ahab_S3_Timeline_1.json")]
    assert f["role"] == "owns" and f["path_id"]
    t = js.loads((tmp_path / f["path"]).read_text(encoding="utf-8"))
    clips = [c for tr in t["tracks"] for c in tr["clips"]]
    assert any(c.get("clip") == "Ishmael_Ahab_S3" for c in clips)
    assert any((c.get("target") or "").endswith("DefaultEffectPivot/SKL3_1") for c in clips)
    assert any("battle_s3_10808" in (c.get("event") or c["name"]) for c in clips)
    assert 1.0 < t["duration"] < 3.0


def test_ut3_card_art_differs_from_ut1(game_catalog, tmp_path):
    from limbex import preview
    a, b = (preview.thumb(game_catalog, "identity", "10813", tmp_path, variant=v) for v in ("ut1", "ut3"))
    assert a and b and a != b and open(a, "rb").read() != open(b, "rb").read()
    assert preview.thumb(game_catalog, "identity", "10101", tmp_path, variant="ut3") is None  # base identity: no UT3


def test_preview_frames_record_the_size_of_the_image_they_saved(game_catalog, tmp_path):
    """Atlas sprites are stored trimmed: drawing the trimmed PNG into the untrimmed rect squished 10802's poses."""
    from PIL import Image
    from limbex import preview
    r = preview.anim(game_catalog, "identity", "10802", tmp_path)
    frames = [f for c in r["clips"] for f in c["frames"] if f.get("file")]
    assert frames and all(Image.open(f["file"]).size == (f["w"], f["h"]) for f in frames)


def test_skill_timelines_play_in_the_preview(game_catalog, tmp_path):
    """Ahab's S3 as the game sequences it: coin timelines 1-4 chained, the body clip placed by each timeline's
    segments, and the effects it switches on with their windows (SKL3_1 at 0.883 s in coin 1)."""
    from limbex import preview
    r = preview.anim(game_catalog, "identity", "10808", tmp_path)
    (tl,) = [c for c in r["clips"] if c.get("action") == "S3" and "Normal" in (c.get("choice") or [])][:1]
    assert tl.get("timeline") and len(tl["frames"]) > 60 and any(f.get("file") for f in tl["frames"])
    first = [e for e in tl["effects"] if e["target"].endswith("SKL3_1")]
    assert first and abs(first[0]["t"] - 0.883) < 0.01 and first[0]["d"] > 0
    assert max(e["t"] for e in tl["effects"]) > 1.5  # later coins follow the first


def test_ego_kind_exports_awakening_and_corrosion_art(game_catalog, tmp_path):
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    assert len(game_catalog.query("ego", {})) >= 118  # 123 entries, 5 cinematic variants fold under their parent
    _, man = _export(game_catalog, ["20103"], tmp_path, kind="ego")
    paths = [f["path"] for it in man["items"] for f in it["files"]]
    assert any("/art/awaken/20103_cg" in p for p in paths) and any("/art/corrosion/20103_e_cg" in p for p in paths), paths
    a, b = (preview.thumb(game_catalog, "ego", "20103", tmp_path, variant=v) for v in ("ut1", "ut3"))
    assert a and b and open(a, "rb").read() != open(b, "rb").read()


def test_layers_show_nothing_before_their_first_sprite(game_catalog, tmp_path):
    """Ring Pointillist Yi Sang S3: Effect_1 (the brush head) and Blood get their first sprite at 1.967 s and have no
    default sprite; the preview used to show them from 0 s (a second brush lying at her feet)."""
    from limbex import preview
    r = preview.anim(game_catalog, "identity", "10109", tmp_path)
    clip = next(c for c in r["clips"] if c["name"] == "Yisang_RingFinger_S3")
    shown = [f["t"] for ly in clip["layers"] for f in ly["frames"] if f.get("on") and f.get("file")]
    assert shown and min(shown) >= 1.95, min(shown)


def test_layer_offsets_are_in_the_body_sprites_pixels(game_catalog, tmp_path):
    """Ring Pointillist Yi Sang S3 from 1.97 s: the brush head (Effect_1) sits at (4.96, 2.18) units from the body; the
    body's parents scale both by 0.5, so in the body sprite's pixels that is (496, 218). Halving it detached the head."""
    from limbex import preview
    r = preview.anim(game_catalog, "identity", "10109", tmp_path)
    clip = next(c for c in r["clips"] if c["name"] == "Yisang_RingFinger_S3")
    f = next(f for ly in clip["layers"] for f in ly["frames"] if abs(f["t"] - 2.0) < 0.02 and f.get("file") and f["dx"] > 200)
    assert abs(f["dx"] - 496) < 3 and abs(f["dy"] - 218) < 3, (f["dx"], f["dy"])


def test_alternate_forms_are_exported(game_catalog, tmp_path):
    """Wild Hunt Heathcliff's mounted form lives in its own prefab (10710_..._RideAppearance)."""
    _, man = _export(game_catalog, ["10710"], tmp_path)
    paths = [f["path"] for it in man["items"] for f in it["files"]]
    ride = [p for p in paths if "/forms/Ride/" in p]
    assert ride and any("/poses/" in p for p in ride), ride[:5]



def test_action_variants_come_from_timeline_groups_and_never_mix(game_catalog, tmp_path):
    """Index Nursefather Yi Sang: every motion slot's timelines hold a normal (group 0) and a Phase 2 (group 1) body
    track; each variant plays only its own art."""
    from limbex import preview
    r = preview.anim(game_catalog, "identity", "10115", tmp_path)
    s1 = {c["variant"]: c for c in r["clips"] if c.get("action") == "S1"}
    assert set(s1) == {"0", "1"} and s1["0"]["variants"] == ["0", "1"]
    p2 = {f["file"] for c in r["clips"] if c["name"] == "YiSang_Index_father_Phase2_S1" for f in c["frames"] if f.get("file")}
    p1 = {f["file"] for c in r["clips"] if c["name"] == "YiSang_Index_father_S1" for f in c["frames"] if f.get("file")}
    got0 = {f["file"] for f in s1["0"]["frames"] if f.get("file")}
    got1 = {f["file"] for f in s1["1"]["frames"] if f.get("file")}
    assert got0 and got0 <= p1 and got1 and got1 <= p2
    assert {c["action"] for c in r["clips"] if c.get("action")} >= {f"S{i}" for i in range(1, 10)}


def test_actions_carry_curated_and_game_labels(game_catalog, tmp_path):
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "identity", "10115", tmp_path)
    s3 = next(c for c in r["clips"] if c.get("action") == "S3" and c["variant"] == "1")
    assert s3["label"]["en"] == "Scythe" and s3["label_source"] == "curated" and s3["variant_label"]["en"] == "Sizzling Wound"
    assert r["stale"] == [] and r["params"]["variant"]["scope"] == "global"
    plain = preview.anim(game_catalog, "identity", "10101", tmp_path)  # no curated file: the game's own skill names
    s1 = next(c for c in plain["clips"] if c.get("action") == "S1")
    assert s1["label"]["en"] == "Deflect" and s1["label_source"] == "game"


def test_ego_skills_play_their_view_sequences(game_catalog, tmp_path):
    """E.G.O skills are played by their own SkillViewEGO prefabs; variant sets are real (Magic Bullet's seven bullets,
    Tears of the Tarnished Blood's Inception / The End)."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    wc = preview.anim(game_catalog, "ego", "20103", tmp_path)  # Wishing Cairn: one timeline per skill
    acts = {c["action"] for c in wc["clips"] if c.get("timeline")}
    assert {"Awakening", "Corrosion"} <= acts and all(c["frames"] for c in wc["clips"] if c.get("timeline"))
    mb = preview.anim(game_catalog, "ego", "21108", tmp_path)
    for a in ("Awakening", "Corrosion"):
        assert len({c["choice"][0] for c in mb["clips"] if c.get("action") == a}) == 7, a  # the bullet
    for c in (c for c in wc["clips"] if c.get("timeline")):  # promotion_Before / After drive the same backdrop: never both
        assert ("promotion", ["promotion_Before", "promotion_After"]) in [(p["name"], p["values"]) for p in c["params"]]
        assert sum(x.startswith("promotion_") for x in c["choice"]) == 1
    tt = preview.anim(game_catalog, "ego", "20608", tmp_path)
    assert {c["choice"][0] for c in tt["clips"] if c.get("action") == "Awakening"} == {"yinglog_1", "yinglog_2"}


def test_cinematic_ego_entries_fold_under_their_parent(game_catalog):
    from limbex import catalog, kinds
    catalog.rebuild_entities(game_catalog, GAME)
    assert kinds.load(game_catalog, "ego", "201011") is None
    assert [c["id"] for c in kinds.load(game_catalog, "ego", "20101").data["cinematic"]] == [201011]


def test_animation_export_assembles_every_variant_with_its_components(game_catalog, tmp_path):
    """Assembled frames include independently animated parts (Ring Pointillist Yi Sang's brush head at (496, 218)
    from the pivot at 2.0 s) and every variant without visiting each one (Index Yi Sang's two forms)."""
    import json as js
    from PIL import Image
    _, man = _export(game_catalog, ["10109", "10115", "10710"], tmp_path, contents={"identity": ["animations"]}, animation={"format": "png"})  # frame by frame: asserts per frame
    paths = {f["path"] for it in man["items"] for f in it["files"]}
    s3 = next(p for p in paths if p.endswith("/animations/S3/animation.json") and "10109" in p)
    m = js.loads((tmp_path / s3).read_text(encoding="utf-8"))
    hx, hy = int(m["pivot"][0] + 496), int(m["pivot"][1] - 218)  # one framing per clip: the pivot is fixed

    def head_at(i):
        im = Image.open(tmp_path / s3.replace("animation.json", f"frame_{i:04d}.png"))
        return max(im.getpixel((hx + dx, hy + dy))[3] for dx in range(-6, 7) for dy in range(-6, 7)) > 0
    assert any(head_at(i) for i in range(m["frames"]))  # the brush head shows at its offset in the sequence
    assert any("/animations/S1/0/" in p for p in paths) and any("/animations/S1/1/" in p for p in paths)
    assert any("10710" in p and "/animations/Ride/" in p for p in paths)  # alternate-form prefabs too


def test_alternate_forms_are_previewable_through_a_form_parameter(game_catalog, tmp_path):
    """Wild Hunt Heathcliff: the mounted Ride prefab's actions sit beside the base form's, chosen by a global Form."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "identity", "10710", tmp_path)
    seq = [c for c in r["clips"] if c.get("timeline")]
    forms = {c["choice"][0] for c in seq}
    assert forms == {"base", "Ride"}
    assert all(c["params"][0]["name"] == "form" and c["params"][0]["values"] == ["base", "Ride"] for c in seq)
    ride = {c["action"] for c in seq if c["choice"][0] == "Ride"}
    assert ride and all(c["frames"] for c in seq if c["choice"][0] == "Ride")


def test_ego_view_renderers_sit_at_their_own_place(game_catalog, tmp_path):
    """Renderers on other tracks of a view are placed where they are relative to the body (21107's effect renderer far
    out at the target); the backdrop map and camera overlays are tagged, kept, and sorted behind / left out of frames."""
    from limbex import catalog, preview, render
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "ego", "21107", tmp_path)
    fx = [ly for c in r["clips"] if c.get("timeline") and c["action"] == "Corrosion" for ly in c["layers"]
          if "SD_Skill_Effect_1" in ly.get("renderer", "")]
    assert fx and max(abs(f["dx"]) for ly in fx for f in ly["frames"] if f.get("file")) > 1000
    wc = preview.anim(game_catalog, "ego", "20103", tmp_path)
    c = next(c for c in wc["clips"] if c.get("timeline") and c["name"] == "Awakening · promotion_After")
    maps = [ly for ly in c["layers"] if ly.get("role") == "map"]
    assert maps and not any(ly["front"] for ly in maps)
    t = next(f["t"] for f in maps[0]["frames"] if f.get("file") and f.get("on"))
    assert len(render.parts(c, t, scenery=True)) > len(render.parts(c, t))  # the map only when asked for


def test_particle_data_is_exported_raw_with_textures_and_timing(game_catalog, tmp_path):
    """Particles aren't drawn yet: their systems, renderers, materials, textures, meshes, transforms and the effect
    windows of every action/variant are kept for later (Magic Bullet's full sequence; Ahab)."""
    import json as js
    _, man = _export(game_catalog, ["21108"], tmp_path, kind="ego", contents={"ego": ["particles"]})
    paths = {f["path"] for it in man["items"] for f in it["files"]}
    sysf = next(p for p in paths if p.endswith("/particles/systems.json"))
    d = js.loads((tmp_path / sysf).read_text(encoding="utf-8"))
    s = d["systems"][0]
    assert len(d["systems"]) > 50 and {"path", "transform", "system", "renderer", "materials"} <= set(s)
    assert "InitialModule" in s["system"] and all(m in d["materials"] for m in s["materials"])
    assert any(m["shader"] for m in d["materials"].values())
    assert any(p.endswith(".png") and "/particles/textures/" in p for p in paths)
    tm = js.loads((tmp_path / sysf.replace("systems.json", "timing.json")).read_text(encoding="utf-8"))
    mb = [a for a in tm if a["action"] in ("Awakening", "Corrosion")]
    assert len(mb) == 28 and all(a["effects"] for a in mb)  # 7 bullets x promotion before/after x 2 skills


def test_one_magic_bullet_animation_exports_alone_with_a_summary_first(game_catalog, tmp_path):
    """Current configuration: one action, one bullet, one promotion state -> one animation, not all 28; the plan says
    how many animations and frames before anything is written; fps and scale apply."""
    import json as js
    from limbex import catalog, export, preview
    catalog.rebuild_entities(game_catalog, GAME)
    preview.anim(game_catalog, "ego", "21108", tmp_path)  # what the inspector already built
    sel = [{"kind": "ego", "key": "21108", "anim": {"actions": ["Corrosion"], "choice": {"set": "_bulletTimelineInfos[2]", "promotion": "promotion_After"}}}]
    opts = {"contents": {"ego": ["animations"]}, "animation": {"fps": 12, "scale": 0.5}}
    p = export.plan(game_catalog, sel, opts)
    assert p["animations"]["animations"] == 1 and p["animations"]["frames"] > 12 and p["animations"]["unmeasured"] == 0
    from limbex import unity
    from limbex.backend import scheduler
    from limbex.backend.lifetime import worker_init
    s = scheduler.Scheduler(4, scheduler.default_budget(), {}, initializer=worker_init,
                            initargs=(unity.use_cab_map, (game_catalog.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
    out = tmp_path / "o"
    export.run(game_catalog, sel, export.Options(**opts), out, s, None, lambda: False, "t")
    mans = sorted(out.rglob("animation.json"))
    assert len(mans) == 1
    m = js.loads(mans[0].read_text(encoding="utf-8"))
    assert m["fps"] == 12 and m["frames"] == p["animations"]["frames"] and m["scale"] == 0.5 and "audio" in m


def test_enemies_are_one_catalogue_by_mode_class_and_format(game_catalog, tmp_path):
    """One Enemies catalogue: every appearance from the regular, focused and support unit tables, tagged with where it
    appears (modes overlap), what it is and how it's fought; prefabs no unit names stay under their internal name."""
    from limbex import catalog, kinds, preview
    catalog.rebuild_entities(game_catalog, GAME)
    assert "abnormality" not in kinds.REGISTRY
    en = {e["key"]: e for e in game_catalog.query("enemy", {})}
    assert len(en) >= 480  # the old two tabs (283 + 385) shared ~170 appearances

    def f(key, facet):
        return {x["value"] for x in game_catalog.facets("enemy", [key]) if x["facet"] == facet}
    assert "abnormality" in f("8633_FourHundredRosesAppearance", "class")  # in the Observation Logs
    assert f("8099_MiddleFinger_Ricardo_2Appearance", "class") >= {"human"} and "focused" in f("8099_MiddleFinger_Ricardo_2Appearance", "format")
    modes = {}
    for x in game_catalog.facets("enemy"):
        if x["facet"] == "mode":
            modes.setdefault(x["key"], set()).add(x["value"])
    assert sum(len(v) > 1 for v in modes.values()) > 100  # modes are tags: many enemies appear in several
    assert {"story", "mirror_dungeon", "railway", "reflectrial", "schemacraft", "luxcavation"} <= set().union(*modes.values())
    assert "support" in f("400038_LCD_AengduAppearance", "function") and "support" in f("9999_VergiliusAppearance", "function")
    assert "mechanism" in f("1460_ProjectorAppearance", "function")  # only ever hidden in battles
    rose = kinds.load(game_catalog, "enemy", "8375A_Barber_Blood_RoseAppearance")
    assert rose and rose.names.get("en") and 90162 in [u["id"] for u in rose.data["units"]]
    loose = [k for k in en if not kinds.load(game_catalog, "enemy", k).data["units"]]
    assert loose and kinds.load(game_catalog, "enemy", loose[0]).names == {"en": loose[0][:-len("Appearance")]}
    r = preview.anim(game_catalog, "enemy", "8633_FourHundredRosesAppearance", tmp_path)
    assert any(c.get("timeline") and c["frames"] for c in r["clips"])

def test_enemy_export_writes_sprites_and_animations(game_catalog, tmp_path):
    _, man = _export(game_catalog, ["8375A_Barber_Blood_RoseAppearance"], tmp_path, kind="enemy", contents={"enemy": ["sprites", "animations"]})
    paths = {f["path"] for it in man["items"] for f in it["files"]}
    assert any("/sprites/" in p and p.endswith(".png") for p in paths)
    assert any("/animations/" in p and p.endswith("animation.json") for p in paths)


def test_audio_banks_are_browsable_by_category_and_export_as_wav(game_catalog, tmp_path):
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)
    au = {e["key"]: e for e in game_catalog.query("audio", {})}
    assert len(au) > 900  # X.bank + X.assets.bank count once
    cats = {f["value"] for f in game_catalog.facets("audio") if f["facet"] == "category"}
    assert {"BGM", "Voice", "SFX", "Story"} <= cats
    bgm = sorted(k for k in au if k.startswith("BGM_Title"))[0]
    _, man = _export(game_catalog, [bgm], tmp_path, kind="audio")
    wavs = [f["path"] for it in man["items"] for f in it["files"] if f["path"].endswith(".wav")]
    assert wavs and all(w.startswith("Audio/BGM/") for w in wavs)


def test_story_art_folders_and_npcs_are_browsable_and_export(game_catalog, tmp_path):
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)
    st = {e["key"]: e for e in game_catalog.query("story", {})}
    types = {f["value"] for f in game_catalog.facets("story") if f["facet"] == "type"}
    assert len(st) > 50 and {"cg", "standing"} <= types and "cg/Ep1" in st
    npc = {e["key"]: e for e in game_catalog.query("npc", {})}
    assert len(npc) > 100
    _, man = _export(game_catalog, ["cg/Ep1"], tmp_path / "s", kind="story")
    pngs = [f["path"] for it in man["items"] for f in it["files"] if f["path"].endswith(".png")]
    assert len(pngs) >= 50 and all(p.startswith("Story/CG/Ep1/") for p in pngs)
    k = next(k for k in npc if "Newbie_A" in k)
    _, man = _export(game_catalog, [k], tmp_path / "n", kind="npc")
    assert any(f["path"].endswith(".png") for it in man["items"] for f in it["files"])


def test_conditional_endings_and_additional_actors_are_separate_parameters(game_catalog, tmp_path):
    """Ahab S3: knockback ending x Normal/Upgrade (independent, 4 combinations); Faust (10216) following another unit's
    skill: whose (UnitID_n, 3 branches); W Corp Yi Sang S3: Normal / Success ending."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)

    def params(key, action):
        cs = [c for c in preview.anim(game_catalog, "identity", key, tmp_path)["clips"] if c.get("action") == action]
        return cs, {p["name"]: p["values"] for c in cs for p in c.get("params", [])}
    cs, ps = params("10808", "S3")
    assert ps.get("knockback") == ["KnockBack_false", "KnockBack_true"] and ps.get("upgrade") == ["Normal", "Upgrade"]
    assert len({tuple(c["choice"]) for c in cs}) == 4
    _, ps = params("10216", "Follow S8")  # CharacterAppearanceFollowProfile: her part in another unit's skill
    assert ps.get("unitid") == ["UnitID_10216", "UnitID_10316", "UnitID_11017"]
    _, ps = params("10106", "S3")
    assert ps.get("yisang_wcorp") == ["Yisang_WCorp_Normal", "Yisang_WCorp_Success"]


def test_exported_frames_match_the_inspector_compositor(game_catalog, tmp_path):
    from PIL import ImageChops, Image
    from limbex import catalog, preview, render
    catalog.rebuild_entities(game_catalog, GAME)
    clips = preview.anim(game_catalog, "identity", "10106", tmp_path / "app")["clips"]
    c = next(c for c in clips if c.get("action") == "S1" and c.get("timeline"))
    sel = [{"kind": "identity", "key": "10106", "anim": {"actions": ["S1"]}}]
    from limbex import export, unity
    from limbex.backend import scheduler
    from limbex.backend.lifetime import worker_init
    s = scheduler.Scheduler(2, scheduler.default_budget(), {}, initializer=worker_init,
                            initargs=(unity.use_cab_map, (game_catalog.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
    export.run(game_catalog, sel, export.Options(contents={"identity": ["animations"]}, animation={"format": "png"}), tmp_path / "o", s, None, lambda: False, "t")
    f = next((tmp_path / "o").rglob("animations/S1/frame_0010.png"))
    ts = render.times(c, 30)
    box = render.bounds([render.parts(c, t) for t in ts])
    want = render.compose(c, ts[10], box)
    assert ImageChops.difference(Image.open(f).convert("RGBA"), want).getbbox() is None


def test_ego_names_its_abnormality_and_every_ego_labels_promotion(game_catalog, tmp_path):
    from limbex import catalog, kinds, preview
    catalog.rebuild_entities(game_catalog, GAME)
    assert kinds.load(game_catalog, "ego", "20102").data["abnormality"]["en"] == "Scorched Girl"
    r = preview.anim(game_catalog, "ego", "20103", tmp_path)
    p = next(p for c in r["clips"] for p in c.get("params", []) if p["name"] == "promotion")
    assert p["label"]["en"] == "Threadspin" and set(p["labels"]) == {"promotion_Before", "promotion_After"} and not r["stale"]


def test_enemy_axes_keep_game_roles_per_encounter_apart_from_community_tiers(game_catalog):
    """Class, function, game role, community tier and format are separate facets; roles keep their encounter and say
    where they come from (docs/enemies.md#enemy-data-model)."""
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)

    def f(key, facet, source=None):
        return {x["value"] for x in game_catalog.facets("enemy", [key]) if x["facet"] == facet and source in (None, x["source"])}
    star = "8104_StarbuckAppearance"
    assert "boss" in f(star, "role", "game") and "mid_boss" in f(star, "tier", "curated")  # game: Canto V boss stage; namu: 5장 하 중간 보스
    hoh = "400008_LCE_HoheheimAppearance"
    assert f(hoh, "function") == {"support"} and "support" not in f(hoh, "class") and "support" not in f(hoh, "format")
    e = game_catalog.entity("enemy", star)
    enc = e["data"]["encounters"]
    assert {"mode": "story", "context": "Canto V", "role": "boss"} in [{k: x[k] for k in ("mode", "context", "role")} for x in enc]
    assert all(c["source"].startswith("https://namu.wiki/") for c in e["data"]["community"])
    assert {x["value"] for x in game_catalog.facets("enemy") if x["facet"] == "role"} >= {"boss", "final_boss", "elite"}
    assert "walpurgis" in {x["value"] for x in game_catalog.facets("enemy") if x["facet"] == "mode"}


def test_shadows_are_enemy_entries_that_reference_their_identity(game_catalog, tmp_path):
    """Shadow units (overridePersonalityId, no appearance) list once per identity and delegate preview, thumbnail and
    export to that identity: its assets are referenced, not copied."""
    from limbex import catalog, export, kinds, preview
    catalog.rebuild_entities(game_catalog, GAME)
    sh = [e for e in game_catalog.query("enemy", {"class": ["shadow"]})]
    assert len(sh) >= 50 and all(e["key"].endswith("_Shadow") for e in sh)
    e = kinds.load(game_catalog, "enemy", "10204_Shadow")
    assert (e.data["ref"]["kind"], e.data["ref"]["key"]) == ("identity", "10204") and e.data["units"] and e.data["encounters"]
    ident = kinds.load(game_catalog, "identity", "10204")
    assert e.names["en"].endswith(ident.names["en"]) and "Peccatulum Invidiae" in e.names["en"]  # one name for all 171: say whose shape
    mod = kinds.get("enemy")
    assert mod.anim_sources(game_catalog, e) == kinds.get("identity").anim_sources(game_catalog, ident)
    o = export.Options()
    assert [j.bundle for j in mod.plan(game_catalog, e, o)] == [j.bundle for j in kinds.get("identity").plan(game_catalog, ident, o)]
    r = preview.anim(game_catalog, "enemy", "10204_Shadow", tmp_path)
    assert r["clips"]


def test_bosses_group_phases_forms_companions_and_parts(game_catalog, tmp_path):
    """Representative bosses: phase prefabs merge into one entry with a phase/form picker; transformations, mode copies
    and companions stay their own entries, linked both ways; skill-only phases are counted, not shown as forms; body
    parts come with their type and flags."""
    from limbex import catalog, kinds
    catalog.rebuild_entities(game_catalog, GAME)
    load = lambda k: kinds.load(game_catalog, "enemy", k)  # noqa: E731
    mod = kinds.get("enemy")

    def rels(e):
        return {m["appearance"]: m["relation"] for m in e.data.get("members", [])}
    don = load("8390_RealDon_1pAppearance")
    assert rels(don)["8410_RealDon_2pAppearance"] == "phase" and load("8410_RealDon_2pAppearance") is None
    assert rels(don)["8403_RealDon_Car_BarberAppearance"] in ("mechanism", "actor")
    assert [s[3] for s in mod.anim_sources(game_catalog, don)][:2] == ["Phase 1", "Phase 2"]
    dong = load("8049_DongLang_1pAppearance")
    assert [rels(dong).get(f"8049_DongLang_{n}pAppearance") for n in (2, 3)] == ["phase", "phase"]
    assert rels(dong)["8050_DongLang_AwakenAppearance"] == "transformation"
    awaken = load("8106_Ahab_AwakenAppearance")
    assert {"key": "8105_AhabAppearance", "relation": "transformation"} in awaken.data["member_of"]
    assert {"key": "8582_Ahab_Awaken_MirrorAppearance", "relation": "phase"} in awaken.data["member_of"]  # MD copy's phase 2
    assert awaken.data["skill_phases"] >= 3  # phaseIDList 8106, 81062, 81063: one prefab
    assert rels(load("8105_AhabAppearance"))["8106_MobiDick_HeartAppearance"] == "component"  # spawned by script: role open
    kromer = load("8029_CromerAppearance")
    assert rels(kromer)["8030_Cromer_2pAppearance"] == "phase"
    assert {p["type"] for p in kromer.data["parts"]["8030_Cromer_2pAppearance"]} >= {"LEFT_ARM", "RIGHT_ARM", "BODY"}
    assert rels(load("1347_Index_fatherAppearance"))["1348_Index_father_Phase2Appearance"] == "phase"
    warden = load("1485_WarderAppearance")
    names = {m["appearance"]: m.get("names", {}).get("en") for m in warden.data["members"]}
    assert names["1487_Warder_3pAppearance"] == "The Chaplain"  # a phase keeps its own name


def test_parts_map_to_their_renderers_and_phases_preview(game_catalog, tmp_path):
    """Kromer's second phase animates through frame-object motions (motionList motionObjects, isSpineAnim 0), now read
    like any clip; its parts map to their normal / destroyed renderers (partsViewInfo; part_spineInfo slots too), and
    the export writes that map beside the phase's files."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "enemy", "8029_CromerAppearance", tmp_path)
    parts = {p["id"]: p for p in r["parts"]["Phase 2"]}
    assert "idle_f1_l4_p2_n" in parts[803001]["normal"] and parts[803003]["destroy"]
    assert parts[803001]["slots"] == ["arm_01"] and parts[803003]["destroy_slots"]
    assert not r.get("unpreviewable") and any("Phase 2" in c.get("choice", []) for c in r["clips"])
    assert "FX_Mon_Cp3_Cromer_Change" in r["transitions"]["Phase 2"] and "Phase 1" not in r["transitions"]  # what the assets hold
    _, man = _export(game_catalog, ["8029_CromerAppearance"], tmp_path, kind="enemy", contents={"enemy": ["sprites"]})
    item = man["items"][0]
    pj = [f["path"] for f in item["files"] if f["path"].endswith("parts.json")]
    assert any(p.endswith("Phase2_8030/parts.json") for p in pj)
    assert [m["relation"] for m in item["members"]] == ["base", "phase"] and item["encounters"]


def test_complete_boss_export_keeps_each_prefab_and_records_how_they_relate(game_catalog, tmp_path):
    """Don Quixote: both phase prefabs exported, each in its own folder; companions (the gondolas...) only on request;
    the manifest names every member, its relation, evidence and folder, and the boss's encounters."""
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)
    _, man = _export(game_catalog, ["8390_RealDon_1pAppearance"], tmp_path / "a", kind="enemy", contents={"enemy": ["sprites"]})
    it = man["items"][0]
    paths = [f["path"] for f in it["files"]]
    assert any("/Phase2_8410/sprites/" in p for p in paths) and not any("/companions/" in p for p in paths)
    m2 = next(m for m in it["members"] if m["appearance"] == "8410_RealDon_2pAppearance")
    assert m2["relation"] == "phase" and m2["folder"] == "Phase2_8410" and m2["evidence"]
    assert {"mode": "story", "context": "Canto VII"}.items() <= next(x for x in it["encounters"] if x["mode"] == "story").items() or \
        any(x["mode"] == "story" for x in it["encounters"])
    _, man = _export(game_catalog, ["8390_RealDon_1pAppearance"], tmp_path / "b", kind="enemy", contents={"enemy": ["sprites", "companions"]})
    assert any("/companions/" in f["path"] for f in man["items"][0]["files"])


def test_shadow_export_writes_its_identitys_assets_and_says_so(game_catalog, tmp_path):
    """A Shadow's export is its identity's: sprites and animations from the identity's own bundles, under the identity's
    folder, with the manifest naming the reference and the Shadow's own encounters."""
    from limbex import catalog, kinds
    catalog.rebuild_entities(game_catalog, GAME)
    _, man = _export(game_catalog, ["10204_Shadow"], tmp_path, kind="enemy", contents={"enemy": ["sprites", "animations"]})
    it = man["items"][0]
    assert it["ref"]["kind"] == "identity" and it["ref"]["key"] == "10204" and it["encounters"]
    ident = kinds.load(game_catalog, "identity", "10204")
    own = {r[0] for r in kinds.get("identity")._rows(game_catalog, ident)}
    files = it["files"]
    assert any("/animations/" in f["path"] for f in files)
    assert any(f.get("role") == "owns" and f["path"].endswith(".png") and "/animations/" not in f["path"] for f in files)  # its battle sprites
    assert not any("portrait" in f["path"].lower() or "skill_icon" in f["path"].lower() for f in files)  # not part of the enemy
    assert {f["bundle"] for f in files if f.get("role") == "owns"} <= own  # read from the identity's own bundles
    assert all((tmp_path / f["path"]).exists() for f in files)
    assert all(f["path"].startswith(kinds.get("identity").folder(ident, __import__("limbex").export.Options()).split("/")[0]) for f in files)


def test_phase_clips_share_actions_so_the_picker_switches_phase(game_catalog, tmp_path):
    """Each phase names its clips after its own prefab (RealDon_1p_Default, RealDon_2p_Default): one action per motion,
    the phase / form picker choosing between them; a later phase's hidden unit doesn't make the boss a mechanism."""
    from limbex import catalog, kinds, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "enemy", "8390_RealDon_1pAppearance", tmp_path)
    default = [c for c in r["clips"] if c.get("action") == "Default"]
    assert sorted(c["choice"][0] for c in default) == ["Phase 1", "Phase 2"]
    assert "mechanism" not in kinds.load(game_catalog, "enemy", "8390_RealDon_1pAppearance").data["functions"]


def test_unclassified_enemies_stay_unknown_unless_the_data_says_more(game_catalog):
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)

    def cls(key):
        return {x["value"] for x in game_catalog.facets("enemy", [key]) if x["facet"] == "class"}
    assert cls("8147_Ordeal_Dawn_Green_AAppearance") == {"ordeal"}  # the game's prefab name says Ordeal
    assert cls("1339_Gregor_EmperorAppearance") == {"unknown"}  # a Distortion, but nothing in the data says so
    assert cls("1411_WaterFishAppearance") == {"abnormality"}  # its Observation Log is keyed by another copy's unit id, same name
    assert cls("9568_YinglongAppearance") == {"abnormality"}  # "Refracted Yinglong": the Railway copy of the logged "Yinglong"
    assert cls("9563_ButterflyofEntangledLives_CocoonAppearance") == {"abnormality"}  # "<abnormality>::The Pupa"
    assert cls("8051_FairyWineAppearance") == {"unknown"}  # "Refracted Fairy Wine": no log under any name
    assert "other" not in {x["value"] for x in game_catalog.facets("enemy") if x["facet"] == "class"}


def test_elite_roles_known_only_from_mirror_dungeon_pools_are_marked_inferred(game_catalog):
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)
    src = {}
    for x in game_catalog.facets("enemy"):
        if x["facet"] == "role" and x["value"] == "elite":
            src.setdefault(x["source"], set()).add(x["key"])
    assert src.get("inferred") and src.get("game")  # Intervallo dungeons' hard_battle nodes are stated; MD pools aren't


def test_phase_and_form_labels_are_localized_and_keep_phase_names(game_catalog, tmp_path):
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "enemy", "1485_WarderAppearance", tmp_path)
    p = next(p for c in r["clips"] for p in c.get("params", []) if p["name"] == "form")
    lab = p["labels"]["Phase 3"]
    assert lab["en"] == "Phase 3 · The Chaplain" and lab["kr"].startswith("페이즈 3 · ") and lab["jp"].startswith("フェーズ 3")
    r = preview.anim(game_catalog, "enemy", "8105_AhabAppearance", tmp_path)
    p = next(p for c in r["clips"] for p in c.get("params", []) if p["name"] == "form")
    assert p["labels"]["Awaken (Mirror)"]["kr"] == "각성 (거울 던전)"


def _clip(r, name, **choice):
    return next(c for c in r["clips"] if c["name"].endswith(name) and all(v in c.get("choice", []) for v in choice.values()))


def _on(clip, t):
    from limbex import render
    return {ly["name"] for ly in clip["layers"] if (g := render.frame_at(ly["frames"], t)) and g.get("on")}


def test_frame_object_motions_play_their_frames_on_the_clips_timing(game_catalog, tmp_path):
    """Brazen Bull animates by switching frame objects (skill1_f1..f5) on and off (m_IsActive curves in
    8041_BrassBull_S1: idle until 0.13 s, f1 0.13-0.2 s ... f5 from 0.43 s); each frame's layers keep their placement
    and draw order. Idle is the prefab's resting pose."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "enemy", "8041_BrassBullAppearance", tmp_path)
    s1 = _clip(r, "8041_BrassBull_S1", state="Intact")
    assert any(n.startswith("idle_f1_") for n in _on(s1, 0.0)) and not any(n.startswith("skill1_") for n in _on(s1, 0.0))
    on = _on(s1, 0.15)  # skill1_f1 only
    assert on and all(n.startswith("skill1_f1_") for n in on)
    assert _on(s1, 0.45) and all(n.startswith("skill1_f5_") for n in _on(s1, 0.45))
    from limbex import render  # sprites authored at another pixels-per-unit (skill2: 25, idle: 100) draw at their size
    s2 = _clip(r, "8041_BrassBull_S2", state="Intact")
    big = next(render.frame_at(ly["frames"], 0.4) for ly in s2["layers"] if ly["name"] == "skill2_f4_l3_p2_nd1")
    small = next(render.frame_at(ly["frames"], 0.1) for ly in s2["layers"] if ly["name"] == "idle_f1_l3_p2_nd1")
    assert abs(big["sx"]) == pytest.approx(4 * abs(small["sx"]), rel=0.01)
    idle = _clip(r, "Default", state="Intact") if any(c["name"].endswith("Default") for c in r["clips"]) else None
    knight = preview.anim(game_catalog, "enemy", "1223_KnightOfDespairAppearance", tmp_path)
    default, move = _clip(knight, "KnightOfDespair_Default"), _clip(knight, "KnightOfDespair_Move")
    assert _on(default, 0.0) and _on(move, 0.0) and _on(move, 0.0) != _on(default, 0.0)  # Move plays the move slot's object
    assert idle is None or _on(idle, 0.0)


def test_part_states_come_from_the_part_map_only(game_catalog, tmp_path):
    """Intact hides what partsViewInfo lists as a part's destroyed renderers; '<part> destroyed' swaps that part's
    normal for destroyed renderers; renderers no part lists are drawn as the prefab has them."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "enemy", "1411_WaterFishAppearance", tmp_path)
    intact = _clip(r, "_Default", state="Intact")
    names = _on(intact, 0.0)
    assert "idle_f1_l2_p4_n" in names and "idle_f1_l1_p4_d" not in names
    states = next(p for p in intact["params"] if p["name"] == "state")["values"]
    assert "All destroyed" in states and len(states) >= 3
    gone = _clip(r, "_Default", state="All destroyed")
    assert "idle_f1_l1_p4_d" in _on(gone, 0.0) and "idle_f1_l2_p4_n" not in _on(gone, 0.0)
    assert {ly.get("part") for ly in intact["layers"]} >= {803104}
    labels = next(p for p in intact["params"] if p["name"] == "state")["labels"]  # part types from the game's part table
    assert not any(v["en"][0].isdigit() for v in labels.values()) and set(r["part_labels"]) >= {"803104"}


def test_frame_objects_without_motion_slots_are_found_from_the_clips(game_catalog, tmp_path):
    """Golden Apple's motion slots name no objects; its clips still switch frame objects on and off, and their parents
    are the motion objects."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "enemy", "8008_Maggotapple_p1Appearance", tmp_path)
    default = next(c for c in r["clips"] if c["name"].endswith("Maggotapple_p1_Default"))
    s1 = next(c for c in r["clips"] if c["name"].endswith("Maggotapple_p1_S1"))
    assert _on(default, 0.0) and _on(s1, 0.2) and not (_on(s1, 0.2) & _on(default, 0.0))


def test_frame_object_clips_take_their_motion_slots_action(game_catalog, tmp_path):
    """Skill slot 1's Timeline plays 8041_BrassBull_S1: AnimationSet makes it action S1 (skills), with the part states;
    the root Animator's _Default is the resting slot (idle/move)."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "enemy", "8041_BrassBullAppearance", tmp_path)
    s1 = next(c for c in r["clips"] if c.get("action") == "S1" and "Intact" in c.get("choice", []))
    idle = _clip(r, "8041_BrassBull_Default", state="Intact")
    assert sum(1 for c in r["clips"] if c.get("action") == "S1") == 2  # Intact and 804102 destroyed, nothing else
    assert (s1.get("action"), s1.get("group")) == ("S1", "skills") and (idle.get("action"), idle.get("group")) == ("Default", "idle/move")


def test_frame_object_export_matches_the_inspector(game_catalog, tmp_path):
    from PIL import ImageChops, Image
    from limbex import catalog, export, preview, render, unity
    from limbex.backend import scheduler
    from limbex.backend.lifetime import worker_init
    catalog.rebuild_entities(game_catalog, GAME)
    clips = preview.anim(game_catalog, "enemy", "8041_BrassBullAppearance", tmp_path / "app")["clips"]
    c = next(c for c in clips if c.get("action") == "S1" and "Intact" in c.get("choice", []))
    sel = [{"kind": "enemy", "key": "8041_BrassBullAppearance", "anim": {"actions": ["S1"], "choice": {"state": "Intact"}}}]
    s = scheduler.Scheduler(2, scheduler.default_budget(), {}, initializer=worker_init,
                            initargs=(unity.use_cab_map, (game_catalog.cab_map(), unity.UnityPy.config.FALLBACK_UNITY_VERSION)))
    export.run(game_catalog, sel, export.Options(contents={"enemy": ["animations"]}, animation={"format": "png"}), tmp_path / "o", s, None, lambda: False, "t")
    f = next((tmp_path / "o").rglob("animations/S1/Intact/frame_0005.png"))
    ts = render.times(c, 30)
    box = render.bounds([render.parts(c, t) for t in ts])
    assert ImageChops.difference(Image.open(f).convert("RGBA"), render.compose(c, ts[5], box)).getbbox() is None


def test_prop_rigs_and_animators_below_the_root_are_read_too(game_catalog, tmp_path):
    """Two variants found by the survey: Nothing There's motion objects are bound relative to an Animator below the
    prefab root; the Green Slime is a few renderers its Default clip only moves (no frame objects)."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    for key in ("8024_Nothing_ThereAppearance", "8109_WalkingPearlAppearance", "8278_TimeGolemAppearance"):
        r = preview.anim(game_catalog, "enemy", key, tmp_path)
        assert any(c.get("layers") and _on(c, 0.0) for c in r["clips"]), key


def test_identities_never_go_through_the_frame_object_reader(game_catalog, tmp_path):
    """Identities' motion slots name no objects either, but they animate by sprite swaps: 0.3 output must not change."""
    from limbex import preview
    for key in ("10109", "10115", "10710"):
        r = preview.anim(game_catalog, "identity", key, tmp_path)
        assert r["clips"] and not any(c.get("motion") == "frame_objects" or any(p["name"] == "state" for p in c.get("params", [])) for c in r["clips"]), key


def test_spine_enemies_export_skeletons_through_the_identity_spine_pipeline(game_catalog, tmp_path):
    """The Red Buddha and Jeanne's third phase animate in Spine (isSpineAnim 1): their skeletons, atlases and pages
    export the way identities' do (paired by name, filed by renderer, rig files), and spine.check finds them complete."""
    from limbex import catalog, spine
    catalog.rebuild_entities(game_catalog, GAME)
    _, man = _export(game_catalog, ["8505_RedBuddhaAppearance", "1522_JeanneAppearance"], tmp_path, kind="enemy",
                     contents={"enemy": ["sprites", "spine"]})
    files = {it["key"]: [f["path"] for f in it["files"]] for it in man["items"]}
    for key, where in (("8505_RedBuddhaAppearance", "/spine/"), ("1522_JeanneAppearance", "Phase3_1524/spine/")):
        sk = [p for p in files[key] if where in p and p.endswith(".json")]
        assert sk and any(p.endswith(".atlas") for p in files[key] if where in p), key
    assert spine.check(tmp_path) == []


def test_assembled_animation_exports_always_carry_the_part_map(game_catalog, tmp_path):
    """Exporting only animations of a multipart enemy still writes its parts.json (part ids, types, intact /
    destroyed renderers) beside the state variants that depend on it; every part's renderers draw inside the frames."""
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)
    _, man = _export(game_catalog, ["1411_WaterFishAppearance"], tmp_path, kind="enemy", contents={"enemy": ["animations"]})
    paths = [f["path"] for it in man["items"] for f in it["files"]]
    assert any(p.endswith("parts.json") for p in paths)
    assert any("/animations/Default/Intact/" in p for p in paths) and any("/animations/Default/All_destroyed/" in p for p in paths)


def test_enemy_actions_carry_the_skill_names_the_game_gives_them(game_catalog, tmp_path):
    """Motion slots aren't skill numbers: Brazen Bull's third skill (804103 'Charge In') plays motion S5, and two
    skills ('Heated Cries', 'Heated Screams') share S4. The names come from the game's skill localization."""
    from limbex import catalog, kinds, preview
    catalog.rebuild_entities(game_catalog, GAME)
    m = kinds.load(game_catalog, "enemy", "8041_BrassBullAppearance").data["motions"]
    assert m["S1"]["en"] == "Ram" and m["S5"]["en"] == "Charge In" and m["S5"]["kr"] == "돌진"
    assert m["S4"]["en"] == "Heated Cries / Heated Screams"
    kromer = kinds.load(game_catalog, "enemy", "8029_CromerAppearance").data
    assert "Default" not in kromer["motions"] and kromer["pose_skills"]["Default"]  # skills done in the idle pose
    r = preview.anim(game_catalog, "enemy", "8041_BrassBullAppearance", tmp_path)
    s5 = next(c for c in r["clips"] if c.get("action") == "S5")
    assert s5["label"]["en"] == "Charge In" and s5.get("label_source") == "game"


def test_prefabs_units_name_exactly_are_catalogued_whatever_their_suffix(game_catalog):
    """Not every prefab ends in 'Appearance': Choi's second phase is '1450_Distorted_ChoiAppearance2p' (linked by the
    game's phaseIDList) and the Queen of Hatred support unit is '400003_QueenOfHatred'. A name a unit's data gives
    exactly is enough; a misspelled one ('DistortedMayors' for the 'DistortedMeyers' prefab) is not guessed."""
    from limbex import catalog, kinds
    catalog.rebuild_entities(game_catalog, GAME)
    assert kinds.load(game_catalog, "enemy", "400003_QueenOfHatred") is not None
    choi = kinds.load(game_catalog, "enemy", "1450_Distorted_ChoiAppearance")
    assert any(m["appearance"] == "1450_Distorted_ChoiAppearance2p" and m["relation"] == "phase" for m in choi.data.get("members", []))
    assert kinds.load(game_catalog, "enemy", "1297_DistortedMayorsAppearance") is None


def test_skill_slots_no_skill_plays_say_so(game_catalog, tmp_path):
    """Headless Ichthys's prefab has an S2 timeline, but none of its units' skills plays S2: the label says so instead
    of a bare slot number."""
    from limbex import catalog, preview
    catalog.rebuild_entities(game_catalog, GAME)
    r = preview.anim(game_catalog, "enemy", "1411_WaterFishAppearance", tmp_path)
    s2 = next(c for c in r["clips"] if c.get("action") == "S2")
    assert s2["label"]["en"] == "S2 (no skill uses it)" and s2["label"]["kr"].startswith("S2")
    assert next(c for c in r["clips"] if c.get("action") == "S1")["label"]["en"] == "Blood Cannon"


def test_unit_appearances_that_differ_only_in_case_attach_to_their_prefab(game_catalog):
    """Units 8375B... name '8375B_Barber_Vamp_RoseAppearance'; the prefab is '8375B_barber_vamp_RoseAppearance'. Case
    alone is no reason to lose them; a different spelling ('Iron' vs 'Iron2') still doesn't match."""
    from limbex import catalog, kinds
    catalog.rebuild_entities(game_catalog, GAME)
    rose = kinds.load(game_catalog, "enemy", "8375B_barber_vamp_RoseAppearance")
    assert rose is not None and rose.data["units"]
    assert kinds.load(game_catalog, "enemy", "8374_Septempeccata_Iron2Appearance").data["units"] == []


def test_npcs_take_their_names_from_the_rpg_localization_through_the_prefab_key(game_catalog):
    """RPG NPC names join prefab -> RPGSystem.prefabKey -> npcKey -> rpg-loc-npc displayName (the folder number isn't
    the key: BenchKid's folder id is the Warden's); placeholders and unnamed UI markers keep their folder name."""
    from limbex import catalog, kinds
    catalog.rebuild_entities(game_catalog, GAME)
    mutt = kinds.load(game_catalog, "npc", "Enemy_NeedleLeatherMutt")
    assert mutt.names["en"] == "Pincushion Glove" and mutt.names.get("kr") and mutt.names.get("jp")
    assert kinds.load(game_catalog, "npc", "NPC_BenchKid_A").names["en"] != "The Warden"
    assert set(kinds.load(game_catalog, "npc", "NPC_Overhead_QuestKill").names) == {"en"}  # a UI marker: folder name only
    named = [e for e in game_catalog.query("npc", {}) if e["names"].get("kr")]
    assert len(named) >= 140


def test_story_characters_assemble_their_expressions_from_the_standing_model(game_catalog, tmp_path):
    """One Story entry per standing art (ScenarioModelCodeAddressable fileName), named from the model codes; the
    preview offers each expression (default body, default + face_<feeling>), assembled from the layers' own
    positions and sort order, the head marker ('pivot') skipped; the export writes each assembled pose and the parts."""
    from PIL import Image
    from limbex import catalog, kinds, preview
    catalog.rebuild_entities(game_catalog, GAME)
    listed = game_catalog.query("story", {})  # the tab's own query: every entry's sort key must compare
    assert any(x["key"] == "character/Sinclair_knight2" for x in listed) and any(x["key"].startswith("cg/") for x in listed)
    e = kinds.load(game_catalog, "story", "character/Sinclair_knight2")
    assert e.names["en"] == "Sinclair · The Knight of the White Moon" and e.names["kr"].startswith("싱클레어") and "기사싱클2" in e.data["codes"]
    r = preview.anim(game_catalog, "story", "character/Sinclair_knight2", tmp_path)
    p = next(p for c in r["clips"] for p in c.get("params", []) if p["name"] == "expression")
    assert {"default", "angry"} <= set(p["values"]) and "pivot" not in p["values"]
    angry = next(c for c in r["clips"] if "angry" in c.get("choice", []))
    im = Image.open(angry["frames"][0]["file"])
    assert im.size == (1746, 1610)  # body 1745x1609 plus the face patch, no pivot marker square
    _, man = _export(game_catalog, ["character/Sinclair_knight2"], tmp_path / "o", kind="story")
    paths = [f["path"] for it in man["items"] for f in it["files"]]
    assert any(p.endswith("poses/angry.png") for p in paths) and any("/parts/" in p and p.endswith("face_angry.png") for p in paths)


def test_backgrounds_list_battle_maps_with_their_composite_and_story_backgrounds(game_catalog, tmp_path):
    """Battle maps: BattleMapPreset_<map> prefabs, previewed by the game's own flattened composite
    (_defaultMapSprite), with the stages that use each; story backgrounds by episode. Export: the composite and the
    map's layer sprites."""
    from limbex import catalog, kinds, unity
    catalog.rebuild_entities(game_catalog, GAME)
    listed = game_catalog.query("background", {})
    battle = [x for x in listed if x["key"].startswith("battle/")]
    story = [x for x in listed if x["key"].startswith("story/")]
    assert len(battle) >= 330 and len(story) >= 600
    e = kinds.load(game_catalog, "background", "battle/Cp6_TCorpBackstreet")
    assert e.data["stages"] > 0 and "story" in e.data["modes"]
    b, pid = kinds.get("background").thumb_source(game_catalog, e)
    assert next(o for o in unity.load(b).objects if o.path_id == pid).peek_name() == "battle_t_backstreet"
    _, man = _export(game_catalog, ["battle/Cp6_TCorpBackstreet"], tmp_path, kind="background")
    paths = [f["path"] for it in man["items"] for f in it["files"]]
    assert any(p.endswith("battle_t_backstreet.png") and "/layers/" not in p for p in paths) and any("/layers/" in p for p in paths)


def test_resources_name_ui_sprites_from_the_games_tables(game_catalog, tmp_path):
    """Resources: UI sprites by category, named from localization (status effects through buff ids / iconIds, skill
    icons and E.G.O gifts by id, panic types, profile banners and tickets, gacha banners, announcers), plus loading,
    chapter and stage-node art. Unnamed ones keep their sprite name."""
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)
    rows = game_catalog.query("resource", {})
    by = {}
    for x in rows:
        by.setdefault(x["key"].split("/", 1)[0], []).append(x)
    assert {"status", "skill", "gift", "panic", "banner", "ticket", "gacha", "announcer", "loading", "chapter", "stagenode"} <= set(by)

    def named(cat):
        xs = by[cat]
        return sum(1 for x in xs if x["names"].get("kr")) / len(xs)
    assert named("status") > 0.9 and named("gift") > 0.95 and named("panic") > 0.95 and named("gacha") > 0.95
    # 61 of 70: case-only slips match (angela / Angela); 9 images no announcer entry names (Saude vs episaude...)
    assert len(by["announcer"]) >= 50 and named("announcer") > 0.85
    assert not any("<" in v for x in rows for v in x["names"].values())  # rich-text tags stripped ("<size=90%>")
    gift = next(x for x in by["gift"] if x["key"] == "gift/1001")
    assert gift["names"]["en"] and not gift["names"]["en"].isdigit()
    _, man = _export(game_catalog, ["gift/1001", "gacha/1"], tmp_path, kind="resource")
    assert all(any(f["path"].endswith(".png") for f in it["files"]) for it in man["items"])


def _server(game_catalog, tmp_path):
    import io
    from limbex.backend import server
    s = server.Server(io.StringIO(), tmp_path)
    s._catalog, s.state["ready"] = game_catalog, True
    return s


def test_lines_give_playable_clips_with_their_subtitles(game_catalog, tmp_path):
    """Lines: an identity's voice lines (text keyed by clip name), a story bank's clips in scene order with speakers,
    an announcer's lines; any clip decodes to a WAV."""
    import wave
    from limbex import catalog
    from limbex.backend import server
    catalog.rebuild_entities(game_catalog, GAME)
    s = _server(game_catalog, tmp_path)
    don = server.lines_list(s, "identity", "10310")["lines"]
    chat = next(x for x in don if x["name"] == "smalltalk_10310_1")
    assert chat["text"]["en"].startswith("Father") and chat["text"]["kr"] and chat["label"]["en"] == "Chatter #1"
    story = server.lines_list(s, "audio", "S1003B")["lines"]
    first = next(x for x in story if x["name"] == "S1001V-035")
    assert first["speaker"]["en"] == "Faust" and first["text"]["en"] and story.index(first) < len(story) - 1
    ann = server.lines_list(s, "resource", "announcer/Angela_announcer")["lines"] or \
        server.lines_list(s, "resource", "announcer/AngelaLoR_announcer")["lines"]
    assert ann and all(x["text"] for x in ann)
    f = server.lines_decode(s, chat["bank"], chat["index"])["file"]
    with wave.open(f) as w:
        assert abs(w.getnframes() / w.getframerate() - 20.17) < 0.1


def test_encounters_list_stages_with_waves_units_and_maps(game_catalog, tmp_path):
    """Encounters: one entry per stage, by mode and context (Canto, theme pack, line, raid, floor); a stage names its
    node where the game does, lists its waves (map carried forward, units with count, level, place and their Enemies
    entry) and previews by its battle map."""
    from limbex import catalog, kinds, unity
    catalog.rebuild_entities(game_catalog, GAME)
    listed = game_catalog.query("encounter", {})
    modes = {x["key"].split("/")[0] for x in listed}
    assert {"story", "mirror_dungeon", "railway", "reflectrial", "schemacraft", "luxcavation"} <= modes
    e = kinds.load(game_catalog, "encounter", "story/battle-story/10602")
    assert e.names["en"] and not e.names["en"].isdigit() and e.data["context"]
    w = e.data["waves"][0]
    assert w["map"] == "Cp6_TCorpBackstreet" and {"id": 90114, "count": 2, "level": 25} in [{k: u[k] for k in ("id", "count", "level")} for u in w["units"]]
    assert all(u.get("enemy") for u in w["units"] if u["place"] == "main")
    b, pid = kinds.get("encounter").thumb_source(game_catalog, e)
    assert next(o for o in unity.load(b).objects if o.path_id == pid).peek_name() == "battle_t_backstreet"
    md = [x for x in listed if x["key"].startswith("mirror_dungeon/")]
    assert len(md) > 2000 and any(x["names"]["en"] for x in md)
    _, man = _export(game_catalog, ["story/battle-story/10602"], tmp_path, kind="encounter")
    paths = [f["path"] for it in man["items"] for f in it["files"]]
    assert any(p.endswith("encounter.json") for p in paths) and any(p.endswith("battle_t_backstreet.png") for p in paths)
    # complete: two stages sharing their map and units export each once, beside the stages' data
    sib = next(x["key"] for x in listed if x["key"] != "story/battle-story/10602" and x["data"]["map"] == "Cp6_TCorpBackstreet"
               and {u["id"] for w in x["data"]["waves"] for u in w["units"]} & {90114, 90115})
    _, man = _export(game_catalog, ["story/battle-story/10602", sib], tmp_path / "complete", kind="encounter",
                     contents={"encounter": ["images", "data", "units"]})
    keys = [(it["kind"], it["key"]) for it in man["items"]]
    assert len(keys) == len(set(keys)) and ("background", "battle/Cp6_TCorpBackstreet") in keys
    assert sum(k == "enemy" for k, _ in keys) >= 2


def test_rpg_swarm_mobs_animate_on_their_data_timing(game_catalog, tmp_path):
    """RPG swarm mobs: visualKey / visualFrameCount / visualFps (and dead / attack) over their sheet slices
    (<visualKey>_<n>): idle 5 frames at 7.317 fps, attack 6 at 12 for the Le Rouge spa staff."""
    from limbex import catalog, kinds, preview
    catalog.rebuild_entities(game_catalog, GAME)
    e = kinds.load(game_catalog, "npc", "swarm/swarm_5f_c2_larouge_spa")
    assert e is not None and e.names["en"]
    r = preview.anim(game_catalog, "npc", "swarm/swarm_5f_c2_larouge_spa", tmp_path)
    idle = next(c for c in r["clips"] if c["action"] == "Idle")
    atk = next(c for c in r["clips"] if c["action"] == "Attack")
    assert len(idle["frames"]) == 5 and abs(idle["frames"][1]["t"] - 1 / 7.317) < 1e-3 and len(atk["frames"]) == 6
    assert all(f["file"] for f in idle["frames"])


def test_story_spine_and_extra_art(game_catalog, tmp_path):
    """Story CG Spine prefabs export their skeletons through the Spine pipeline, complete by spine.check; the extra
    art folders (Mirror Dungeon events, Sephirah, credits, tutorial screenshots, Schemacraft) are Resources."""
    from limbex import catalog, spine
    catalog.rebuild_entities(game_catalog, GAME)
    sp = [x["key"] for x in game_catalog.query("story", {}) if x["key"].startswith("spine/")]
    assert 2 <= len(sp) < 23  # only prefabs that reach a Spine atlas; most "StorySpine" prefabs are effect objects
    _, man = _export(game_catalog, sp[:2], tmp_path, kind="story")
    assert any(f["path"].endswith(".atlas") for it in man["items"] for f in it["files"]) and spine.check(tmp_path) == []
    cats = {x["key"].split("/")[0] for x in game_catalog.query("resource", {})}
    assert {"md_event", "sephirah", "credits", "tutorial", "schemacraft"} <= cats


def test_story_dialogue_is_listed_from_the_text_itself_with_voice_and_art_flagged_separately(game_catalog, tmp_path):
    """Every story with dialogue is a Story entry, art or audio or not: the Arknights collaboration's (retired) stories
    sit under "Pilgrimage of Compassion" with their speakers, no voice and missing speaker art said as such; a Canto's
    voiced story plays its lines; export writes text, JSON and (voiced only) subtitles."""
    import glob
    from limbex import catalog, kinds
    from limbex.backend import server as srv
    catalog.rebuild_entities(game_catalog, GAME)
    files = glob.glob(os.path.join(GAME, "LimbusCompany_Data/Assets/Resources_moved/Localize/en/StoryData/EN_*.json"))
    dl = {x["key"][9:]: x for x in game_catalog.query("story", {}) if x["key"].startswith("dialogue/")}
    assert len(dl) >= len(files) * 0.99
    pc = dl["PC01A"]["data"]
    assert pc["episode_name"] == "Pilgrimage of Compassion" and pc["lines"] > 20 and not pc["voiced"]
    assert "Amiya" in " ".join(pc["missing_art"]) and dl["PC02B"]["data"]["basis"] == "family"
    assert dl["S602B"]["data"]["voiced"] and dl["S602B"]["data"]["episode_name"]
    s = _server(game_catalog, tmp_path / "srv")
    got = srv.lines_list(s, "story", "dialogue/PC01A")["lines"]
    assert got[0]["text"]["en"].startswith("All remaining enemies") and got[0]["speaker"]["en"] and not got[0].get("bank")
    voiced = srv.lines_list(s, "story", "dialogue/S602B")["lines"]
    assert any(x.get("bank") for x in voiced) and all(x["text"] for x in voiced)
    _, man = _export(game_catalog, ["dialogue/PC01A", "dialogue/S602B"], tmp_path, kind="story")
    paths = [f["path"] for it in man["items"] for f in it["files"]]
    assert any(p.endswith("PC01A.txt") for p in paths) and any(p.endswith("PC01A.json") for p in paths)
    assert any(p.endswith("S602B.srt") for p in paths) and not any(p.endswith("PC01A.srt") for p in paths)


def test_cutscene_only_appearances_are_found_and_cross_referenced_not_passed_off_as_rigs(game_catalog, tmp_path):
    """In-battle cutscene prefabs (ProduceObject_*) are Story cutscenes. A unit whose battle prefab is gone but whose
    appearance survives inside one (the collaboration's Last Knight, by name; the distorted Mayors, stored as
    "Meyers", by its id) is named on that cutscene, and the stages it fights in point at the cutscene, not an Enemies
    rig."""
    from limbex import catalog, kinds, preview
    catalog.rebuild_entities(game_catalog, GAME)
    cs = {x["key"]: x for x in game_catalog.query("story", {}) if x["key"].startswith("cutscene/")}
    assert len(cs) > 100
    lk = cs["cutscene/ProduceObject_1288"]["data"]["appearances"]
    assert any(a["object"] == "1288_LastKnight_Appearance" and a["match"] == "name" for a in lk)
    my = [a for c in cs.values() for a in c["data"].get("appearances") or [] if a["object"].startswith("1297_")]
    assert my and my[0]["match"] == "id" and my[0]["expected"] == "1297_DistortedMayorsAppearance"
    r = preview.anim(game_catalog, "story", "cutscene/ProduceObject_1288", tmp_path)
    assert r["clips"]
    enc = [x for x in game_catalog.query("encounter", {}) if any(u["id"] == 1288 for w in x["data"]["waves"] for u in w["units"])]
    assert enc and all(u.get("cutscene") == "cutscene/ProduceObject_1288" and not u.get("enemy")
                       for x in enc for w in x["data"]["waves"] for u in w["units"] if u["id"] == 1288)
    _, man = _export(game_catalog, ["cutscene/ProduceObject_1288"], tmp_path / "x", kind="story")
    assert any(f["path"].endswith(".png") for it in man["items"] for f in it["files"])


def test_event_facet_groups_a_release_across_categories_from_its_data_files(game_catalog):
    """The Event facet: rows keep the release code of the static-data file they came from (enemy-pilgrimage.json);
    the collaboration's stages, enemies, dialogue, maps and announcer all group under "Pilgrimage of Compassion",
    named from its own subchapters. Nothing is called retired."""
    from limbex import catalog
    catalog.rebuild_entities(game_catalog, GAME)
    def tagged(kind, code="pilgrimage"):
        return [x["key"] for x in game_catalog.query(kind, {"event": [code]})]
    assert any(k.endswith("/912001") for k in tagged("encounter"))
    assert "dialogue/PC01A" in tagged("story") and "cutscene/ProduceObject_1288" in tagged("story")  # no Enemies: no battle prefab left
    assert any("Cp8.5-2" in k for k in tagged("background")) and any("Amiya" in k for k in tagged("resource"))
    labels = {f["value"]: f["labels"]["en"] for f in game_catalog.facet_values("encounter") if f["facet"] == "event"}
    assert labels["pilgrimage"] == "Pilgrimage of Compassion" and len(labels) > 10
    assert not any("retired" in l.lower() for l in labels.values())
