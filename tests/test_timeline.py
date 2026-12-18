import types

from limbex import timeline


class SF:
    def __init__(self):
        self.objects = {}


class O:
    def __init__(self, sf, pid, tname, tree=None, cls=None, path=""):
        self.assets_file, self.path_id, self.type = sf, pid, types.SimpleNamespace(name=tname)
        self._t, self.cls, self.path = tree or {}, cls or tname, path
        sf.objects[pid] = self

    def read_typetree(self):
        return self._t


P = lambda pid: {"m_FileID": 0, "m_PathID": pid}  # noqa: E731


def clip(start, dur, asset, name="", clip_in=0.0):
    return {"m_Start": start, "m_Duration": dur, "m_ClipIn": clip_in, "m_TimeScale": 1.0, "m_Asset": P(asset), "m_DisplayName": name}


def test_a_skill_timeline_reads_as_tracks_of_timed_clips_bound_to_her_objects():
    """Ahab S3: body clip in two pieces, an effect object switched on by exposed reference, a voice line."""
    sf = SF()
    O(sf, 1, "Animator", path="")
    O(sf, 2, "AnimationClip", {"m_Name": "Ishmael_Ahab_S3"})
    O(sf, 3, "MonoBehaviour", {"m_Clip": P(2)}, cls="AnimationPlayableAsset")
    O(sf, 4, "MonoBehaviour", {"exposedReference": {"exposedName": -2070231813, "defaultValue": P(0)}}, cls="EffectActivateTimelineClip")
    O(sf, 5, "MonoBehaviour", {}, cls="CharacterAttackEffect", path="Pivot/DefaultEffectPivot/SKL3_4")
    O(sf, 6, "MonoBehaviour", {"eventName": "event:/voice/battle_s3_10808_1_1-01", "EventReference": {"Guid": {}}}, cls="FMODEventPlayable")
    O(sf, 7, "MonoBehaviour", {"m_Time": 0.5, "strength": 2.0}, cls="CharacterAppearanceMarker_CameraShaker")
    O(sf, 10, "MonoBehaviour", {"m_Name": "Animation Track", "m_Muted": 0, "m_Clips": [clip(0.2, 0.9, 3, "S3", 0.1), clip(0, 0.1, 3, "S3")],
                                "m_Children": [], "m_Markers": {"m_Objects": [P(7)]}}, cls="AnimationTrack")
    O(sf, 11, "MonoBehaviour", {"m_Name": "Effects", "m_Muted": 0, "m_Clips": [clip(0.883, 0.15, 4, "SKL3_4")], "m_Children": []}, cls="EffectActivateTimelineTrack")
    O(sf, 12, "MonoBehaviour", {"m_Name": "Voice", "m_Muted": 1, "m_Clips": [clip(1.083, 0.359, 6)], "m_Children": []}, cls="FMODCustomTrack_Voice")
    O(sf, 13, "MonoBehaviour", {"m_Name": "Group", "m_Clips": [], "m_Children": [P(11), P(12)]}, cls="GroupTrack")
    tl = O(sf, 20, "MonoBehaviour", {"m_Name": "Ishmael_Ahab_S3_Timeline_1", "m_Tracks": [P(10), P(13)]}, cls="TimelineAsset")
    d = O(sf, 30, "PlayableDirector", {"m_SceneBindings": [{"key": P(10), "value": P(1)}],
                                         "m_ExposedReferences": {"m_References": [["-2070231813", P(5)]]}})
    target = lambda o, fid, pid: sf.objects.get(pid)  # noqa: E731
    t = timeline.read(tl, d, target, lambda o: o.cls, lambda o: o.path)
    assert t["name"] == "Ishmael_Ahab_S3_Timeline_1" and abs(t["duration"] - 1.442) < 1e-9
    anim, fx, voice = t["tracks"]
    assert anim["type"] == "AnimationTrack" and anim["bound"] == "" and [c["start"] for c in anim["clips"]] == [0, 0.2]
    assert anim["clips"][1] == {"start": 0.2, "duration": 0.9, "clip_in": 0.1, "time_scale": 1.0, "type": "AnimationPlayableAsset",
                                "name": "S3", "clip": "Ishmael_Ahab_S3"}
    assert anim["markers"] == [{"time": 0.5, "type": "CharacterAppearanceMarker_CameraShaker", "strength": 2.0}]
    assert fx["group"] == "Group" and fx["clips"][0]["target"] == "Pivot/DefaultEffectPivot/SKL3_4"
    assert voice["muted"] and voice["clips"][0]["event"] == "event:/voice/battle_s3_10808_1_1-01"
