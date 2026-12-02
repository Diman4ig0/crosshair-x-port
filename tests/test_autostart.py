"""Tests for autostart escaping, single backup and atomic install."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent
TOOL = SRC / "linux" / "tools" / "autostart.py"


def load(tmp: Path):
    spec = importlib.util.spec_from_file_location("autostart", TOOL)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(m)
    m.AUTOSTART_DIR = tmp / "autostart"
    return m


def call(m, *args: str) -> int:
    old = sys.argv
    sys.argv = ["autostart.py", *args]
    try:
        return m.main()
    finally:
        sys.argv = old


def test_exec_escapes_shell_expansion(tmp_path: Path):
    m = load(tmp_path)
    weird = tmp_path / 'run $HOME `whoami` 100%.sh'
    rendered = m.render(weird, tmp_path / "icon.png")
    assert r"\$HOME" in rendered
    assert r"\`whoami\`" in rendered
    assert "100%%" in rendered
    assert "\nExec=\"" in rendered


def test_install_backs_up_once_and_writes_atomically(tmp_path: Path):
    m = load(tmp_path)
    launcher = tmp_path / "run.sh"
    launcher.write_text("#!/bin/sh\n", encoding="utf-8")
    dest = m.target_path()
    dest.parent.mkdir(parents=True)
    dest.write_text("OLD FILE", encoding="utf-8")
    assert call(m, "--install", "--exec", str(launcher)) == 0
    backups = list(dest.parent.glob("crosshair-x.desktop.bak-*"))
    assert len(backups) == 1 and backups[0].read_text() == "OLD FILE"
    assert dest.read_text() == m.render(launcher, m.default_icon())
    # a later install must not clobber the original backup
    dest.write_text("user edit", encoding="utf-8")
    assert call(m, "--install", "--exec", str(launcher)) == 0
    assert len(list(dest.parent.glob("crosshair-x.desktop.bak-*"))) == 1
    assert backups[0].read_text() == "OLD FILE"
    assert "user edit" not in dest.read_text()
    assert not list(dest.parent.glob("crosshair-x.desktop.*.tmp"))


def test_failed_replace_does_not_damage_existing_file(tmp_path: Path, monkeypatch):
    m = load(tmp_path)
    launcher = tmp_path / "run.sh"
    launcher.write_text("#!/bin/sh\n", encoding="utf-8")
    dest = m.target_path()
    dest.parent.mkdir(parents=True)
    dest.write_text("ORIGINAL", encoding="utf-8")
    def boom(*_a, **_k):
        raise OSError("simulated replace failure")
    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="simulated"):
        call(m, "--install", "--exec", str(launcher))
    assert dest.read_text() == "ORIGINAL"
    assert not list(dest.parent.glob("crosshair-x.desktop.*.tmp"))
