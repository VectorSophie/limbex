import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "packaging"))
import build  # noqa: E402

PINS = json.loads((ROOT / "packaging" / "pins.json").read_text(encoding="utf-8"))


def _entries():
    for group in ("python", "vgmstream"):
        for target, e in PINS[group].items():
            yield f"{group}/{target}", e
    for target, ws in PINS["wheels"].items():
        for w in ws:
            yield f"wheels/{target}/{w['name']}", w


def test_every_pin_has_https_url_and_sha256():
    entries = list(_entries())
    assert len(entries) > 10
    for name, e in entries:
        assert e["url"].startswith("https://"), name
        assert re.fullmatch(r"[0-9a-f]{64}", e["sha256"]), name


def test_no_fmod_in_wheels():
    for target, ws in PINS["wheels"].items():
        assert not [w for w in ws if re.search(r"(?i)fmod", w["name"])], target
        assert {"UnityPy", "Pillow"} <= {w["project"] for w in ws}


def test_forbidden_files_are_found(tmp_path):
    for rel in ("runtime/x/fmodex64.dll", "app/limbex/Mikodacs.otf", "a/b/__data", "x.bank", "lib/libfmod.so.13", "ok.txt"):
        p = tmp_path / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"x")
    bad = sorted(Path(f).name for f in build.forbidden(tmp_path))
    assert bad == ["Mikodacs.otf", "__data", "fmodex64.dll", "libfmod.so.13", "x.bank"]


def test_dry_run_lists_layout(tmp_path):
    exe = tmp_path / "limbex"; exe.write_bytes(b"x")
    r = subprocess.run([sys.executable, str(ROOT / "packaging" / "build.py"), "--target", "linux64", "--exe", str(exe),
                        "--dry-run"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    for part in ("runtime/", "app/limbex/", "tools/vgmstream/", "THIRD_PARTY_NOTICES.md", "README.txt", "limbex"):
        assert part in r.stdout, part


def test_unitypy_textures_work_without_fmod():
    # packages never contain fmod_toolkit, but UnityPy.export imports it eagerly (AudioClipConverter)
    code = ("import sys; sys.modules['fmod_toolkit'] = None\n"
            "import limbex, UnityPy.export\n"
            "try:\n    sys.modules['fmod_toolkit'].raw_to_wav(None, None, 0, 0, 0)\n"
            "except RuntimeError as e:\n    print('stub:', e)\n")
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and "stub: " in r.stdout, r.stderr


def test_wheels_cover_the_dependency_closure():
    import importlib.metadata as m
    seen, todo = set(), ["UnityPy", "Pillow"]
    while todo:
        k = re.sub(r"[-_.]+", "-", todo.pop()).lower()
        if k in seen or k == "fmod-toolkit":  # never packaged; limbex stubs it (see limbex/__init__.py)
            continue
        seen.add(k)
        todo += [re.split(r"[ ;<>=!~\[(]", r, maxsplit=1)[0] for r in m.distribution(k).requires or [] if ";" not in r]
    for target, ws in PINS["wheels"].items():
        assert seen <= {re.sub(r"[-_.]+", "-", w["project"]).lower() for w in ws}, target


def test_smoke_script_passes_on_this_python(tmp_path):
    r = subprocess.run([sys.executable, "-I", str(ROOT / "packaging" / "smoke.py"), sys.executable, "--require-vgmstream=no"],
                       capture_output=True, text=True, timeout=120, cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "smoke ok" in r.stdout and "worker gone after stdin EOF" in r.stdout
