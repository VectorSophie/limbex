import struct

from limbex import preview


class FakeClip:
    def __init__(self, keys, curve_count=3):
        words = []
        for t, curve, v in keys:
            words += list(struct.unpack("<2I", struct.pack("<fI", t, 1)))
            words += list(struct.unpack("<5I", struct.pack("<I4f", curve, 0, 0, 0, v)))
        self.tt = {
            "m_ClipBindingConstant": {
                "genericBindings": [{"isPPtrCurve": False, "typeID": 4, "attribute": 1, "path": 1},
                                    {"isPPtrCurve": True, "typeID": 212, "attribute": 0, "path": 77}],
                "pptrCurveMapping": [{"m_FileID": 0, "m_PathID": 10}, {"m_FileID": 0, "m_PathID": 11}]},
            "m_MuscleClip": {"m_Clip": {"data": {"m_StreamedClip": {"data": words, "curveCount": curve_count}}}}}

    def read_typetree(self):
        return self.tt


def test_clip_frames_decodes_synthetic():
    clip = FakeClip([(-3.4e38, 3, 0), (0.0, 3, 0), (0.25, 3, 1), (float("inf"), 3, 1)])
    out = preview.clip_frames(clip)
    assert [(t, p["m_PathID"], path) for t, p, path in out] == [(0.0, 10, 77), (0.25, 11, 77)]


def test_clip_rank_order():
    names = ["Ishmael_Dead", "Recorded (2)", "Ishmael_S3", "Ishmael_Default", "Ishmael_Unknown", "Ishmael_S1"]
    assert sorted(names, key=preview.clip_rank) == ["Ishmael_Default", "Ishmael_S1", "Ishmael_S3", "Ishmael_Dead",
                                                    "Ishmael_Unknown", "Recorded (2)"]


def test_single_pose_clip_keeps_its_only_key():
    """Idle clips with one sprite store it only in the pre-roll frame (t = -3.4e38)."""
    out = preview.clip_frames(FakeClip([(-3.4e38, 3, 1), (float("inf"), 3, 1)]))
    assert [(t, p["m_PathID"]) for t, p, _ in out] == [(0.0, 11)]


def test_preroll_ignored_when_real_keys_exist():
    out = preview.clip_frames(FakeClip([(-3.4e38, 3, 0), (0.0167, 3, 0), (0.2, 3, 1), (float("inf"), 3, 1)]))
    assert [(round(t, 4), p["m_PathID"]) for t, p, _ in out] == [(0.0167, 10), (0.2, 11)]


def test_split_layers_body_is_most_varied_renderer():
    def pp(i):
        return {"m_FileID": 0, "m_PathID": i}
    frames = [(0, pp(1), 77), (0.1, pp(2), 77), (0.2, pp(3), 77), (0, pp(9), 55), (0.2, pp(9), 55), (0.3, pp(8), 55)]
    body, other = preview.split_layers(frames)
    assert sorted(p["m_PathID"] for p in body) == [1, 2, 3] and sorted(p["m_PathID"] for p in other) == [8, 9]


def test_evicted_bundles_are_freed(monkeypatch):
    import gc
    import weakref
    from limbex import preview

    class Env:  # like UnityPy's Environment <-> files: freed only by the cycle collector
        def __init__(self):
            self.me = self
    refs = []

    def load(path):
        e = Env(); refs.append(weakref.ref(e)); return e
    monkeypatch.setattr(preview.unity, "load", load)
    monkeypatch.setattr(preview, "_ENVS", preview.OrderedDict())
    gc.disable()
    try:
        for b in ("a", "b", "c"):
            preview._env(b)
        assert refs[0]() is None and refs[1]() is None and refs[2]() is not None  # one bundle held per worker
    finally:
        gc.enable()


def _words(frames):
    """Streamed clip words: [(time, [(curve, a, b, c, v)])]."""
    w = []
    for t, keys in frames:
        w += list(struct.unpack("<2I", struct.pack("<fI", t, len(keys))))
        for k in keys:
            w += list(struct.unpack("<5I", struct.pack("<I4f", *k)))
    return w


def test_clip_tracks_reads_streamed_dense_and_constant_curves_by_global_index():
    """Curve indices run over every binding in order (streamed, then dense, then constant floats, sprite swaps last)."""
    en, alpha = 3305885265, 304273561  # crc32 of m_Enabled, m_Color.a
    tt = {"m_ClipBindingConstant": {
        "genericBindings": [{"isPPtrCurve": False, "typeID": 4, "attribute": 1, "path": 1},       # curves 0-2
                            {"isPPtrCurve": False, "typeID": 212, "attribute": en, "path": 2},    # 3 (dense)
                            {"isPPtrCurve": False, "typeID": 212, "attribute": alpha, "path": 2},  # 4 (constant)
                            {"isPPtrCurve": True, "typeID": 212, "attribute": 0, "path": 2}],     # 5 (sprite)
        "pptrCurveMapping": [{"m_FileID": 0, "m_PathID": 10}]},
        "m_MuscleClip": {"m_Clip": {"data": {
            "m_StreamedClip": {"curveCount": 3, "data": _words([(0.0, [(0, 0, 0, 2, 1), (1, 0, 0, 0, 5), (2, 0, 0, 0, 0), (5, 0, 0, 0, 0)]),
                                                                (float("inf"), [])])},
            "m_DenseClip": {"m_FrameCount": 2, "m_CurveCount": 1, "m_SampleRate": 2.0, "m_BeginTime": 0.0, "m_SampleArray": [0.0, 1.0]},
            "m_ConstantClip": {"data": [0.75]}}}}}
    floats, frames = preview.clip_tracks(tt)
    pos = floats[(1, 4, 1)]
    assert pos[0](0.5) == 2.0 and pos[1](0.5) == 5.0 and pos[2](0.5) == 0.0  # hermite: 2*dt + 1
    assert floats[(2, 212, en)][0](0.25) == 0.5 and floats[(2, 212, en)][0](3) == 1.0
    assert floats[(2, 212, alpha)][0](9) == 0.75
    assert [(t, p["m_PathID"], path) for t, p, path in frames] == [(0.0, 10, 2)]


def test_place_composes_the_transform_chain_with_animated_curves():
    """Child-to-root: local position/scale/rotation per node, animated values winning over the prefab's."""
    chain = [{"hash": 2, "pos": (1.0, 0.0), "scale": (1.0, 1.0), "rot": 0.0, "active": True},
             {"hash": 1, "pos": (10.0, 0.0), "scale": (2.0, 2.0), "rot": 90.0, "active": True}]
    (x, y), (sx, sy), on = preview.place(chain, 0.0, {})
    assert (round(x, 6), round(y, 6), sx, sy, on) == (10.0, 2.0, 2.0, 2.0, True)
    floats = {(1, 4, 1): [lambda t: 0.0, lambda t: 5.0, lambda t: 0.0],  # parent animated to (0, 5)
              (2, 1, 2086281974): [lambda t: 0.0 if t < 1 else 1.0]}     # child GameObject inactive until t=1
    (x, y), _, on = preview.place(chain, 0.5, floats)
    assert (round(x, 6), round(y, 6), on) == (0.0, 7.0, False)
    assert preview.place(chain, 1.5, floats)[2] is True
