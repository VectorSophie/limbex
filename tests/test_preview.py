import struct

from limbex import preview


class FakeClip:
    def __init__(self, keys, curve_count=1):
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
    clip = FakeClip([(-3.4e38, 1, 0), (0.0, 1, 0), (0.25, 1, 1), (float("inf"), 1, 1)])
    out = preview.clip_frames(clip)
    assert [(t, p["m_PathID"], path) for t, p, path in out] == [(0.0, 10, 77), (0.25, 11, 77)]


def test_clip_rank_order():
    names = ["Ishmael_Dead", "Recorded (2)", "Ishmael_S3", "Ishmael_Default", "Ishmael_Unknown", "Ishmael_S1"]
    assert sorted(names, key=preview.clip_rank) == ["Ishmael_Default", "Ishmael_S1", "Ishmael_S3", "Ishmael_Dead",
                                                    "Ishmael_Unknown", "Recorded (2)"]


def test_single_pose_clip_keeps_its_only_key():
    """Idle clips with one sprite store it only in the pre-roll frame (t = -3.4e38)."""
    out = preview.clip_frames(FakeClip([(-3.4e38, 1, 1), (float("inf"), 1, 1)]))
    assert [(t, p["m_PathID"]) for t, p, _ in out] == [(0.0, 11)]


def test_preroll_ignored_when_real_keys_exist():
    out = preview.clip_frames(FakeClip([(-3.4e38, 1, 0), (0.0167, 1, 0), (0.2, 1, 1), (float("inf"), 1, 1)]))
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
