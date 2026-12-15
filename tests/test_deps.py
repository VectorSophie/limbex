import hashlib
import io

import pytest

from limbex import deps, spine


def test_fetch_requires_consent(tmp_path):
    with pytest.raises(deps.ConsentRequired) as e:
        deps.fetch_converter(False, tmp_path, opener=lambda url: io.BytesIO(b"x"))
    assert "Noncommercial" in str(e.value) and not list(tmp_path.iterdir())


def test_checksum_mismatch_rejected(tmp_path):
    with pytest.raises(deps.ChecksumMismatch):
        deps.fetch_converter(True, tmp_path, opener=lambda url: io.BytesIO(b"not the converter"))
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_checksum_match_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(spine, "RELEASE_SHA256", hashlib.sha256(b"exe").hexdigest())
    p = deps.fetch_converter(True, tmp_path, opener=lambda url: io.BytesIO(b"exe"))
    assert p.read_bytes() == b"exe" and p.name == "SpineSkeletonDataConverter.exe"


def test_status_shape(tmp_path):
    s = deps.status({}, tmp_path)
    assert set(s) == {"vgmstream", "converter"}
