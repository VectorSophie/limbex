"""Extract a Limbus Company sinner's art, animations and voice from your own game install."""
__version__ = "0.5.1.dev0"


def _fmod_stub():
    """UnityPy.export imports fmod_toolkit eagerly (for AudioClip); packages never ship FMOD, and limbex decodes audio
    with vgmstream. Without the optional fmod extra, a stand-in keeps textures/sprites importable."""
    import importlib.machinery
    import importlib.util
    import sys
    import types
    if importlib.util.find_spec("fmod_toolkit") is not None:
        return

    def raw_to_wav(*_a, **_k):
        raise RuntimeError("FMOD isn't included in limbex; audio is decoded with vgmstream")
    m = types.ModuleType("fmod_toolkit")
    m.__spec__ = importlib.machinery.ModuleSpec("fmod_toolkit", None)
    m.raw_to_wav, m.LIMBEX_STANDIN = raw_to_wav, True  # voice.fmod_available() tells it from the real one
    sys.modules["fmod_toolkit"] = m


_fmod_stub()
