#!/usr/bin/env python3
"""Minimal Electron asar reader.

The asar format (Electron/pacman):

    offset 0   uint32 LE = 4              size of the next field
    offset 4   uint32 LE = headerSize     total size of the header
    offset 8   uint32 LE = 4
    offset 12  uint32 LE = jsonSize       length of the JSON
    offset 16  bytes[jsonSize]            JSON tree of files
    offset 8 + headerSize                 start of the file data

Why a custom one instead of `npx @electron/asar`: the goal is only to look inside
the 113 MB bundle without unpacking it entirely and without pulling npm packages.

Usage:
    asar_ls.py list <file.asar>                list all files
    asar_ls.py list <file.asar> build/         list by prefix
    asar_ls.py extract <file.asar> <prefix> <dir>   extract everything by prefix
    asar_ls.py <file.asar> [prefix]            old syntax means list
"""

from __future__ import annotations

import json
import os
import struct
import sys


class Asar:
    def __init__(self, path: str) -> None:
        self.path = path
        with open(path, "rb") as fh:
            head = fh.read(16)
            if len(head) < 16:
                raise ValueError("file too small to be an asar")
            _pickle, self.header_size, _p2, self.json_size = struct.unpack("<IIII", head)
            raw = fh.read(self.json_size)
        self.header = json.loads(raw.decode("utf-8"))
        self.data_offset = 8 + self.header_size
        # keep the descriptor: contents are read later, on demand
        self.fh = open(path, "rb")

    def __enter__(self) -> "Asar":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        if self.fh is not None and not self.fh.closed:
            self.fh.close()

    def _walk(self, node: dict, prefix: str = ""):
        files = node.get("files", {})
        for name, entry in files.items():
            path = f"{prefix}{name}"
            if "files" in entry:
                yield from self._walk(entry, path + "/")
            else:
                yield path, entry

    def entries(self):
        for path, entry in self._walk(self.header):
            yield path, entry

    def find(self, relpath: str) -> dict:
        """Return the entry for an exact path relative to the asar root."""
        node = self.header
        for part in relpath.strip("/").split("/"):
            if not part:
                continue
            if "files" not in node or part not in node["files"]:
                raise KeyError(relpath)
            node = node["files"][part]
        return node

    def read(self, relpath: str) -> bytes:
        entry = self.find(relpath)
        if "files" in entry:
            raise IsADirectoryError(relpath)
        if entry.get("unpacked"):
            raise FileNotFoundError(
                f"{relpath} is marked as unpacked, it sits next to it in app.asar.unpacked/"
            )
        offset = int(entry["offset"])
        size = int(entry["size"])
        self.fh.seek(self.data_offset + offset)
        data = self.fh.read(size)
        if len(data) != size:
            raise IOError(f"read {len(data)} of {size} bytes for {relpath}")
        return data

    def extract(self, relpath: str, dest: str) -> None:
        data = self.read(relpath)
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(data)

    def extract_prefix(self, prefix: str, dest_root: str) -> int:
        n = 0
        for path, entry in self.entries():
            if not path.startswith(prefix):
                continue
            if "files" in entry or entry.get("unpacked"):
                continue
            self.extract(path, os.path.join(dest_root, path))
            n += 1
        return n


def main(argv: list[str]) -> int:
    # Subcommands: list (default) and extract. Listing stays available without
    # a subcommand so the old form `asar_ls.py <file> [prefix]` keeps working.
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2 if len(argv) < 2 else 0

    args = argv[1:]
    cmd = "list"
    if args and args[0] in ("list", "extract"):
        cmd, args = args[0], args[1:]
    if not args:
        print(__doc__)
        return 2

    a = Asar(args[0])

    if cmd == "extract":
        if len(args) < 3:
            sys.exit("Usage: asar_ls.py extract <file.asar> <prefix> <dir>")
        prefix, dest = args[1], args[2]
        n = a.extract_prefix(prefix, dest)
        print(f"Extracted {n} files with prefix '{prefix}' into {dest}", file=sys.stderr)
        a.close()
        return 0

    prefix = args[1] if len(args) > 1 else ""
    count = 0
    total = 0
    for path, entry in a.entries():
        if prefix and not path.startswith(prefix):
            continue
        size = entry.get("size", 0)
        total += size
        count += 1
        flags = " [unpacked]" if entry.get("unpacked") else ""
        print(f"{size:>12,}  {path}{flags}")
    print(f"\n{count} files, {total:,} bytes", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
