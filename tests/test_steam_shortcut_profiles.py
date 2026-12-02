"""Profile discovery for steam-shortcut.py (temp HOME/XDG dirs only)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent
TOOL = SRC / "linux" / "tools" / "steam-shortcut.py"


def load():
    spec = importlib.util.spec_from_file_location("steam_shortcut_profiles", TOOL)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(m)
    m.steam_pid = lambda: None
    return m


def env(monkeypatch, home: Path, xdg: Path | None = None):
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("STEAM_DIR", raising=False)
    if xdg is None:
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    else:
        monkeypatch.setenv("XDG_DATA_HOME", str(xdg))


def write_vdf(cfg: Path):
    raw = bytearray()
    cfg.mkdir(parents=True, exist_ok=True)
    m = load()
    m.serialize((m.T_OBJECT, ("", [])), raw)
    raw.append(m.T_END)
    (cfg / "shortcuts.vdf").write_bytes(bytes(raw))


def test_xdg_data_home_profile_found(tmp_path: Path, monkeypatch):
    m = load()
    home = tmp_path / "home"
    xdg = tmp_path / "xdg"
    cfg = xdg / "Steam/userdata/123/config"
    write_vdf(cfg)
    env(monkeypatch, home, xdg)
    assert m.shortcuts_path() == cfg / "shortcuts.vdf"


def test_symlinked_steam_roots_are_not_ambiguous(tmp_path: Path, monkeypatch):
    m = load()
    home = tmp_path / "home"
    real = home / ".local/share/Steam"
    cfg = real / "userdata/1/config"
    write_vdf(cfg)
    (home / ".steam").mkdir(parents=True)
    (home / ".steam/steam").symlink_to(real, target_is_directory=True)
    env(monkeypatch, home)
    assert m.shortcuts_path() == cfg / "shortcuts.vdf"


def test_flatpak_root_found(tmp_path: Path, monkeypatch):
    m = load()
    home = tmp_path / "home"
    cfg = home / ".var/app/com.valvesoftware.Steam/data/Steam/userdata/9/config"
    write_vdf(cfg)
    env(monkeypatch, home, tmp_path / "empty-xdg")
    assert m.shortcuts_path() == cfg / "shortcuts.vdf"


def test_ambiguous_profiles_refused(tmp_path: Path, monkeypatch):
    m = load()
    home = tmp_path / "home"
    xdg = tmp_path / "xdg"
    a = home / ".local/share/Steam/userdata/1/config"
    b = xdg / "Steam/userdata/2/config"
    write_vdf(a)
    write_vdf(b)
    env(monkeypatch, home, xdg)
    with pytest.raises(SystemExit) as exc:
        m.shortcuts_path()
    assert "multiple Steam profiles" in str(exc.value)
    assert "--profile" in str(exc.value)


def test_explicit_profile_overrides_ambiguity(tmp_path: Path, monkeypatch):
    m = load()
    home = tmp_path / "home"
    xdg = tmp_path / "xdg"
    a = home / ".local/share/Steam/userdata/1/config"
    b = xdg / "Steam/userdata/2/config"
    write_vdf(a)
    write_vdf(b)
    env(monkeypatch, home, xdg)
    old = sys.argv
    sys.argv = ["steam-shortcut.py", "--show", "--profile", str(b)]
    try:
        assert m.main() == 0
    finally:
        sys.argv = old
