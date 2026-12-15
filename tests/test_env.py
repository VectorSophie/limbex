from limbex import env, paths


def _game(tmp_path):
    g = tmp_path / "Limbus Company"
    (g / "LimbusCompany_Data").mkdir(parents=True)
    (g / "LimbusCompany_Data" / "globalgamemanagers").write_bytes(b"x")
    return g


def test_env_cache_empty(tmp_path, monkeypatch):
    g = _game(tmp_path)
    (tmp_path / "ProjectMoon_LimbusCompany").mkdir()
    monkeypatch.setattr(paths, "find_game", lambda: None)
    r = env.detect({"game_dir": str(g), "cache_dir": str(tmp_path / "ProjectMoon_LimbusCompany")})
    assert r["status"] == "cache_empty" and r["game"] == str(g)
    assert "open" in r["fix"].lower() and "once" in r["fix"].lower()


def test_env_game_not_found(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "find_game", lambda: None)
    monkeypatch.setattr(paths, "find_cache", lambda game=None: None)
    r = env.detect({})
    assert r["status"] == "game_not_found" and r["game"] is None and r["fix"]


def test_env_ok(tmp_path, monkeypatch):
    g = _game(tmp_path)
    c = tmp_path / "ProjectMoon_LimbusCompany"
    (c / "a" / "b").mkdir(parents=True)
    (c / "a" / "b" / "__data").write_bytes(b"x")
    (g / "LimbusCompany_Data/Assets/Resources_moved/Localize/kr").mkdir(parents=True)
    monkeypatch.setattr(paths, "find_game", lambda: g)
    r = env.detect({})
    assert r["status"] == "ok" and r["cache"] == str(c) and r["langs"] == ["kr"]


def test_app_dir_override(tmp_path):
    assert paths.app_dir({"cache_dir_override": str(tmp_path / "x")}) == tmp_path / "x"
