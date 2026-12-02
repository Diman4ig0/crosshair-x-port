"""Safety tests for the minimal asar reader used by install.sh."""

from __future__ import annotations

import importlib.util
import json
import struct
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent
TOOL = SRC / "docs" / "tools" / "asar_ls.py"


def load():
    spec = importlib.util.spec_from_file_location("asar_ls", TOOL)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(m)
    return m


def make_asar(path: Path, files: dict[str, bytes], unpacked: tuple[str, ...] = ()) -> None:
    """Build a tiny, valid asar with real pickle framing."""
    header: dict = {"files": {}}
    data = b""
    for name, payload in files.items():
        parts = name.split("/")
        node = header
        for part in parts[:-1]:
            child = node["files"].get(part)
            if child is None:
                child = {"files": {}}
                node["files"][part] = child
            node = child
        entry = {"offset": str(len(data)), "size": str(len(payload))}
        if name in unpacked:
            entry["unpacked"] = True
        node["files"][parts[-1]] = entry
        data += payload
    js = json.dumps(header, separators=(",", ":")).encode("utf-8")
    aligned = js + b"\x00" * ((-len(js)) % 4)
    payload = struct.pack("<I", len(js)) + aligned
    header_buf = struct.pack("<I", len(payload)) + payload
    path.write_bytes(struct.pack("<II", 4, len(header_buf)) + header_buf + data)


def test_extract_prefix_is_component_wise(tmp_path: Path):
    m = load()
    archive = tmp_path / "tiny.asar"
    make_asar(archive, {"out/main/index.js": b"MAIN", "outliers/secret.txt": b"SECRET"})
    dest = tmp_path / "dest"
    n = m.Asar(str(archive)).extract_prefix("out", str(dest))
    assert n == 1
    assert (dest / "out/main/index.js").read_bytes() == b"MAIN"
    assert not (dest / "outliers").exists()


def test_extract_rejects_parent_and_absolute_paths(tmp_path: Path):
    m = load()
    archive = tmp_path / "evil.asar"
    make_asar(archive, {
        "out/ok.txt": b"OK",
        "../outside.txt": b"ESCAPE",
        "out/../../outside2.txt": b"ESCAPE2",
        "/absolute.txt": b"ABS",
    })
    dest = tmp_path / "dest"
    with pytest.raises(ValueError, match="unsafe|parent|absolute|escapes"):
        m.Asar(str(archive)).extract_prefix("", str(dest))
    assert not (tmp_path / "outside.txt").exists()
    assert not (tmp_path / "outside2.txt").exists()
    assert not (Path("/absolute.txt")).exists()


def test_unpacked_entries_are_reported(tmp_path: Path, capsys):
    m = load()
    archive = tmp_path / "tiny.asar"
    make_asar(archive, {"out/a.js": b"A", "out/b.node": b"B"}, unpacked=("out/b.node",))
    dest = tmp_path / "dest"
    n = m.Asar(str(archive)).extract_prefix("out", str(dest))
    assert n == 1
    assert not (dest / "out/b.node").exists()
    assert "unpacked" in capsys.readouterr().err


def test_bad_header_fields_rejected(tmp_path: Path):
    m = load()
    archive = tmp_path / "bad.asar"
    make_asar(archive, {"a.txt": b"hi"})
    raw = bytearray(archive.read_bytes())
    raw[0] = 7  # bad pickle magic
    archive.write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="magic"):
        m.Asar(str(archive))
    raw[0] = 4
    raw[4:8] = struct.pack("<I", 1)  # header too small
    archive.write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="header size"):
        m.Asar(str(archive))
    archive.write_bytes(b"XXXX")
    with pytest.raises(ValueError, match="too small"):
        m.Asar(str(archive))


def test_list_prefix_is_component_wise(tmp_path: Path, capsys):
    m = load()
    archive = tmp_path / "tiny.asar"
    make_asar(archive, {"out/main/index.js": b"MAIN", "outliers/secret.txt": b"SECRET"})
    assert m.main(["asar_ls.py", "list", str(archive), "out"]) == 0
    out = capsys.readouterr().out
    assert "out/main/index.js" in out
    assert "outliers" not in out


def test_read_rejects_negative_or_broken_entry(tmp_path: Path):
    m = load()
    archive = tmp_path / "tiny.asar"
    make_asar(archive, {"a.txt": b"hi"})
    a = m.Asar(str(archive))
    a.header["files"]["a.txt"]["size"] = "-3"
    with pytest.raises(ValueError, match="negative"):
        a.read("a.txt")
    a.close()
