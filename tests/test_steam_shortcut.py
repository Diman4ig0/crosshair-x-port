"""Tests for Steam non-Steam shortcut VDF handling (temp HOME only)."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TOOL = SRC / "linux" / "tools" / "steam-shortcut.py"


def load():
    spec = importlib.util.spec_from_file_location("steam_shortcut", TOOL)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(m)
    m.steam_pid = lambda: None
    return m


def setup(tmp: Path):
    cfg = tmp / ".local/share/Steam/userdata/111/config"
    cfg.mkdir(parents=True)
    path = cfg / "shortcuts.vdf"
    m = load()
    items = [
        (m.T_OBJECT, ("0", m.build_entry("A", '"/a"', '"/"', -1, '"/icon"')[1][1])),
        (m.T_OBJECT, ("1", m.build_entry("B", '"/b"', '"/"', -2, '"/icon"')[1][1])),
    ]
    raw = bytearray()
    m.serialize((0x00, ("", items)), raw)
    raw.append(m.T_END)
    path.write_bytes(bytes(raw))
    os.environ["HOME"] = str(tmp)
    return m, path


def call(m, *args):
    old = sys.argv
    sys.argv = ["steam-shortcut.py", *args]
    try:
        return m.main()
    finally:
        sys.argv = old


def entries(m, path: Path):
    root_t, (name, items), consumed = m.parse(path.read_bytes())
    return [(it[1][0], {k: v for _, (k, v) in [(f[0], f[1]) for f in it[1][1]]}) for it in items]


def test_rename_preserves_ordinal_key(tmp_path: Path):
    m, path = setup(tmp_path)
    assert call(m, "--rename", "A", "C") == 0
    es = entries(m, path)
    assert es[0][0] == "0" and es[0][1]["AppName"] == "C"
    assert es[1][0] == "1" and es[1][1]["AppName"] == "B"
    assert len(list(path.parent.glob("shortcuts.vdf.bak-*"))) == 1


def test_round_trip_after_write(tmp_path: Path):
    m, path = setup(tmp_path)
    raw = path.read_bytes()
    t, v, used = m.parse(raw)
    out = bytearray()
    m.serialize((t, v), out)
    out += raw[used:]
    assert bytes(out) == raw
    assert call(m, "--remove", "B") == 0
    assert len(entries(m, path)) == 1


def test_show_is_read_only(tmp_path: Path):
    m, path = setup(tmp_path)
    before = path.read_bytes()
    assert call(m, "--show") == 0
    assert path.read_bytes() == before
