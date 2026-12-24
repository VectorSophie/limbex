"""Playable lines: sound clips with their subtitles and speakers, for the inspector's Lines view
(docs/game-data-notes.md#audio-and-ui-text).

- A sound bank lists its clips (vgmstream's FSB5 listing: name, subsong index, duration).
- Voice text joins by clip name: the localization rows' id *is* the clip name (PersonalityVoiceDlg, EGOVoiceDig,
  BattleAnnouncerDlg, BattleSpeechBubbleDlg). A clip with a "-NN" coin suffix falls back to its base line's text.
- Story lines join through the scene scripts (Story/Effect/<story>.json: line id -> voice clip) to StoryData text,
  speakers named by ScenarioModelCodes.
Decoding is vgmstream's, on demand, cached as WAV.
"""
import json
import os
import re
import subprocess
from pathlib import Path

from . import deps

LANGS = ("en", "kr", "jp")
VOICE_DIRS = ("PersonalityVoiceDlg", "EGOVoiceDig", "BattleAnnouncerDlg")


def _clean(t):
    """One line of plain text: the game's rich-text tags (<color=...>, <b>...) and line breaks removed."""
    return " ".join(re.sub(r"<[^>]+>", "", str(t)).split())


def _rows(f):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8-sig")).get("dataList") or []
    except (ValueError, OSError):
        return []


def subtitles(localize):
    """{clip name: {"text": {lang}, "label": {lang}, "group": file stem}} from the voice text tables."""
    out = {}
    base = Path(localize)
    for lang in LANGS:
        files = [f for d in VOICE_DIRS for f in sorted((base / lang / d).glob("*.json"))]
        files += sorted((base / lang).glob(f"{lang.upper()}_BattleSpeechBubbleDlg*.json"))
        for f in files:
            group = f.stem[len(lang) + 1:] if f.stem.upper().startswith(lang.upper() + "_") else f.stem
            for r in _rows(f):
                if not isinstance(r, dict) or not r.get("id") or not r.get("dlg"):
                    continue
                e = out.setdefault(str(r["id"]), {"text": {}, "label": {}, "group": group})
                e["text"][lang] = _clean(r["dlg"])
                if r.get("desc"):
                    e["label"][lang] = str(r["desc"])
    return out


def text_for(subs, clip):
    """A clip's subtitle {lang: text}, its "-NN" coin variant falling back to the base line; None if the game has none."""
    e = subs.get(clip) or subs.get(re.sub(r"-\d+$", "", clip))
    return e["text"] if e else None


def parse_listing(stdout):
    """vgmstream -I -m JSON lines -> [{index, name, duration (s)}]."""
    out = []
    for line in stdout.splitlines():
        if line.startswith("{"):
            d = json.loads(line)
            out.append({"index": d["streamInfo"]["index"], "name": d["streamInfo"]["name"],
                        "duration": round(d.get("numberOfSamples", 0) / (d.get("sampleRate") or 1), 2)})
    return out


def bank_listing(assets_bank):
    r = subprocess.run([deps.vgmstream(), "-I", "-m", "-S", "0", assets_bank], capture_output=True, text=True, encoding="utf-8")
    return parse_listing(r.stdout)


def decode(assets_bank, index, cache_dir):
    """One clip -> a cached .wav (decoded once)."""
    from . import voice
    dst = os.path.join(cache_dir, Path(assets_bank).name, f"{int(index)}.wav")
    if not os.path.exists(dst):
        voice.decode(assets_bank, int(index), dst)
    return dst


def speakers(localize):
    """{model code: {lang: name}} from ScenarioModelCodes."""
    out = {}
    for lang in LANGS:
        for f in sorted((Path(localize) / lang).glob(f"{lang.upper()}_ScenarioModelCodes*.json")):
            for r in _rows(f):
                if isinstance(r, dict) and r.get("id") and r.get("name"):
                    out.setdefault(r["id"], {})[lang] = r["name"]
    return out


def story_text(localize, story):
    """{line id: {"model", "text": {lang}}} for one story (StoryData)."""
    out = {}
    for lang in LANGS:
        for r in _rows(Path(localize) / lang / "StoryData" / f"{lang.upper()}_{story}.json"):
            if isinstance(r, dict) and isinstance(r.get("id"), int) and r.get("content"):
                e = out.setdefault(r["id"], {"model": r.get("model"), "text": {}})
                e["text"][lang] = _clean(r["content"])
    return out
