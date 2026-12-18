import json
import re
import subprocess

import pytest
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
    for part in ("runtime/", "app/limbex/", "tools/vgmstream/", "LICENSE", "THIRD_PARTY_NOTICES.md", "README.txt", "limbex-cli", "limbex"):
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


def _pe(imports, machine=0x8664):
    """Minimal PE32+ with one section holding an import table naming `imports`."""
    import struct
    sect_rva, sect_off = 0x1000, 0x400
    names, descs = b"", []
    base = 20 * (len(imports) + 1)
    for n in imports:
        descs.append(struct.pack("<IIIII", 0, 0, 0, sect_rva + base + len(names), 0))
        names += n.encode() + b"\0"
    body = b"".join(descs) + b"\0" * 20 + names
    opt = bytearray(240)
    struct.pack_into("<H", opt, 0, 0x20B)
    struct.pack_into("<I", opt, 108, 16)                      # NumberOfRvaAndSizes
    struct.pack_into("<II", opt, 112 + 8, sect_rva, len(body))  # data directory 1: imports
    coff = struct.pack("<HHIIIHH", machine, 1, 0, 0, 0, len(opt), 0x22)
    sect = struct.pack("<8sIIIIIIHHI", b".idata", len(body), sect_rva, len(body), sect_off, 0, 0, 0, 0, 0)
    head = bytearray(b"MZ" + b"\0" * 0x3A + struct.pack("<I", 0x40)) + b"PE\0\0" + coff + bytes(opt) + sect
    return bytes(head.ljust(sect_off, b"\0")) + body


def test_pe_imports_reads_the_import_table(tmp_path):
    from build import pe_imports
    f = tmp_path / "x.pyd"; f.write_bytes(_pe(["python312.dll", "MSVCP140.dll", "KERNEL32.dll"]))
    assert pe_imports(f) == ["python312.dll", "msvcp140.dll", "kernel32.dll"]


def test_unresolved_dlls_are_found(tmp_path):
    from build import unresolved_dlls
    (tmp_path / "runtime").mkdir(); (tmp_path / "runtime" / "python312.dll").write_bytes(_pe(["kernel32.dll"]))
    (tmp_path / "runtime" / "a.pyd").write_bytes(_pe(["python312.dll", "msvcp140.dll", "api-ms-win-crt-heap-l1-1-0.dll"]))
    (tmp_path / "tools").mkdir(); (tmp_path / "tools" / "v.exe").write_bytes(_pe(["avcodec-61.dll"]))
    (tmp_path / "tools" / "avcodec-61.dll").write_bytes(_pe(["user32.dll"]))
    assert unresolved_dlls(tmp_path) == {"runtime/a.pyd": ["msvcp140.dll"]}


def test_win64_build_needs_the_msvc_runtime(tmp_path):
    exe = tmp_path / "limbex.exe"; exe.write_bytes(b"x")
    r = subprocess.run([sys.executable, str(ROOT / "packaging" / "build.py"), "--target", "win64", "--exe", str(exe),
                        "--out", str(tmp_path / "out")], capture_output=True, text=True)
    assert r.returncode != 0 and "--vcredist" in r.stderr


def test_smoke_times_out_on_a_silent_backend(tmp_path, monkeypatch):
    import time
    import smoke
    script = "import sys, time\nif '-m' in sys.argv: time.sleep(60)\n"  # imports pass, the backend never answers
    if sys.platform == "win32":  # no shebangs: a .cmd that hands its arguments to the script
        (tmp_path / "fake.py").write_text(script)
        fake = tmp_path / "py.cmd"
        fake.write_text(f'@"{sys.executable}" "%~dp0fake.py" %*\r\n')
    else:
        fake = tmp_path / "py"
        fake.write_text(f"#!{sys.executable}\n" + script)
        fake.chmod(0o755)
    monkeypatch.setattr(smoke, "HELLO_S", 1)
    t = time.time()
    try:
        smoke.main(str(fake), False)
    except AssertionError as e:
        assert "hello" in str(e)
    else:
        raise AssertionError("smoke passed against a backend that never answered")
    assert time.time() - t < 15


def test_fmod_standin_is_a_proper_module_and_says_what_it_is():
    code = ("import sys, importlib.util; sys.modules['fmod_toolkit'] = None; del sys.modules['fmod_toolkit']\n"
            "import builtins; real = importlib.util.find_spec\n"
            "importlib.util.find_spec = lambda n, *a: None if n == 'fmod_toolkit' else real(n, *a)\n"
            "import limbex; importlib.util.find_spec = real\n"
            "from limbex import voice\n"
            "assert importlib.util.find_spec('fmod_toolkit') is not None  # no ValueError from a spec-less stand-in\n"
            "assert not voice.fmod_available()\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_voice_without_a_decoder_fails_clearly_and_caches_nothing(tmp_path, monkeypatch):
    from limbex import deps, voice
    (tmp_path / "banks").mkdir(); (tmp_path / "banks" / "a.bank").write_bytes(b"x")
    monkeypatch.setattr(deps, "vgmstream", lambda: None)
    monkeypatch.setattr(voice, "fmod_available", lambda: False)
    with pytest.raises(RuntimeError, match="vgmstream"):
        voice.clip_index([tmp_path / "banks"], tmp_path / "out", 1)
    assert not (tmp_path / "out" / ".index" / "clips.json").exists()


def test_unreadable_banks_are_reported_and_not_cached(tmp_path, monkeypatch):
    from limbex import deps, voice
    (tmp_path / "banks").mkdir()
    for n in ("a", "b"):
        (tmp_path / "banks" / f"{n}.bank").write_bytes(b"x")
    monkeypatch.setattr(deps, "vgmstream", lambda: "/bin/true")

    def list_bank(b):
        if b.endswith("b.bank"):
            raise OSError("truncated")
        return ["hello"]
    monkeypatch.setattr(voice, "list_bank", list_bank)
    logs = []
    idx = voice.clip_index([tmp_path / "banks"], tmp_path / "out", 0, log=logs.append)
    assert idx[str(tmp_path / "banks" / "a.bank")] == ["hello"]
    assert any("b.bank" in l and "truncated" in l for l in logs)
    assert not (tmp_path / "out" / ".index" / "clips.json").exists()  # a later run retries the bad bank


def test_the_wheel_carries_every_engine_module(tmp_path):
    """A normal (non-editable) install must have every subpackage: packages=["limbex"] once dropped backend/ and kinds/."""
    pytest.importorskip("setuptools", reason="building the wheel needs setuptools (pip install setuptools)")
    import subprocess, sys, zipfile
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    import shutil
    src = tmp_path / "src"; src.mkdir()  # a copy: building in place leaves build/ and egg-info in the repo
    shutil.copy(root / "pyproject.toml", src)
    shutil.copytree(root / "limbex", src / "limbex", ignore=shutil.ignore_patterns("__pycache__"))
    r = subprocess.run([sys.executable, "-c", f"import setuptools.build_meta as b; b.build_wheel({str(tmp_path)!r})"],
                       cwd=src, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    (whl,) = tmp_path.glob("limbex-*.whl")
    inside = set(zipfile.ZipFile(whl).namelist())
    want = {p.relative_to(root).as_posix() for p in (root / "limbex").rglob("*") if p.suffix in (".py", ".json") and "__pycache__" not in p.parts}
    assert want <= inside, sorted(want - inside)[:5]
