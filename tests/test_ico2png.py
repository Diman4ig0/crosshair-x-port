"""Bounds, PNG validation and atomic-write tests for ico2png.py."""

from __future__ import annotations

import importlib.util
import struct
import sys
import zlib
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent
TOOL = SRC / "linux" / "tools" / "ico2png.py"
PNG_SIG = b"\x89PNG\r\n\x1a\n"


def load():
    spec = importlib.util.spec_from_file_location("ico2png", TOOL)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(m)
    return m


def chunk(kind: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))


def make_png(with_iend: bool = True) -> bytes:
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    png = PNG_SIG + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
    return png + (chunk(b"IEND", b"") if with_iend else b"")


def make_ico(png: bytes, size: int | None = None, doff: int | None = None) -> bytes:
    entry = struct.pack("<BBBBHHII", 1, 1, 0, 0, 1, 32,
                        len(png) if size is None else size,
                        22 if doff is None else doff)
    return b"\x00\x00\x01\x00" + struct.pack("<H", 1) + entry + png


def call(m, *args: str) -> int:
    old = sys.argv
    sys.argv = ["ico2png.py", *args]
    try:
        return m.main()
    finally:
        sys.argv = old


def test_valid_ico_writes_complete_png(tmp_path: Path):
    m = load()
    src = tmp_path / "logo.ico"
    png = make_png()
    src.write_bytes(make_ico(png))
    assert call(m, str(src)) == 0
    assert (tmp_path / "logo.png").read_bytes() == png


def test_truncated_png_rejected(tmp_path: Path):
    m = load()
    src = tmp_path / "bad.ico"
    png = make_png(with_iend=False) + b"\x00" * 3  # 17 bytes, invalid PNG
    src.write_bytes(make_ico(png))
    with pytest.raises(SystemExit, match="complete PNG"):
        call(m, str(src))
    assert not (tmp_path / "bad.png").exists()


def test_out_of_bounds_offset_rejected(tmp_path: Path):
    m = load()
    src = tmp_path / "bad.ico"
    src.write_bytes(make_ico(make_png(), doff=9999))
    with pytest.raises(SystemExit, match="past the end"):
        call(m, str(src))


def test_tiny_size_rejected(tmp_path: Path):
    m = load()
    src = tmp_path / "bad.ico"
    src.write_bytes(make_ico(make_png(), size=4))
    with pytest.raises(SystemExit, match="invalid offset/size"):
        call(m, str(src))


def test_failed_replace_keeps_existing_output(tmp_path: Path, monkeypatch):
    m = load()
    src = tmp_path / "logo.ico"
    src.write_bytes(make_ico(make_png()))
    dst = tmp_path / "logo.png"
    dst.write_bytes(b"OLD CONTENT")
    def boom(*_a, **_k):
        raise OSError("simulated replace failure")
    monkeypatch.setattr(m.os, "replace", boom)
    with pytest.raises(OSError, match="simulated"):
        call(m, str(src))
    assert dst.read_bytes() == b"OLD CONTENT"
    assert not list(tmp_path.glob("logo.png.*.tmp"))
