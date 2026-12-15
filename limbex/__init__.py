"""Extract a Limbus Company sinner's art, animations and voice from your own game install."""
__version__ = "0.2.0"


def _fmod_stub():
    """UnityPy.export imports fmod_toolkit eagerly (for AudioClip); packages never ship FMOD, and limbex decodes audio
    with vgmstream. Without the optional fmod extra, a stand-in keeps textures/sprites importable."""
    import importlib.util
    import sys
    import types
    if importlib.util.find_spec("fmod_toolkit") is not None:
        return

    def raw_to_wav(*_a, **_k):
        raise RuntimeError("FMOD isn't included in limbex; audio is decoded with vgmstream")
    sys.modules["fmod_toolkit"] = types.SimpleNamespace(__name__="fmod_toolkit", raw_to_wav=raw_to_wav)


_fmod_stub()
