#!/usr/bin/env python3
"""Minimal Electron asar reader.

The asar format (Electron/pacman):

    offset 0   uint32 LE = 4              size of the next field
    offset 4   uint32 LE = headerSize     total size of the header
    offset 8   uint32 LE = payloadSize    pickle payload (jsonSize + JSON)
    offset 12  uint32 LE = jsonSize       length of the JSON
    offset 16  bytes[jsonSize]            JSON tree of files
    offset 8 + headerSize                 start of the file data

Why a custom one instead of `npx @electron/asar`: the goal is only to look inside
the 113 MB bundle without unpacking it entirely and without pulling npm packages.

Safety: paths from the header are untrusted. Extraction refuses absolute paths,
`..` components and anything resolving outside the destination root; prefix
matching is component-wise ("out" does not match "outliers"); entries marked as
`unpacked` are reported, not silently ignored.

Usage:
    asar_ls.py list <file.asar>                list all files
    asar_ls.py list <file.asar> build/         list by prefix
    asar_ls.py extract <file.asar> <prefix> <dir>   extract everything by prefix
    asar_ls.py <file.asar> [prefix]            old syntax means list
"""

from __future__ import annotations

import json
import os
import re
import struct
import sys
from pathlib import Path


def matches_prefix(path: str, prefix: str) -> bool:
    """Component-wise prefix match: "out" matches "out/x", not "outliers"."""
    p = prefix.strip("/")
    if not p:
        return True
    return path == p or path.startswith(p + "/")


def safe_dest(dest_root: str | os.PathLike[str], relpath: str) -> Path:
    """Resolve an asar entry under dest_root, refusing escapes."""
    root = Path(dest_root).resolve()
    if not relpath or os.path.isabs(relpath) or relpath.startswith("\\"):
        raise ValueError(f"absolute or empty path: {relpath!r}")
    parts = re.split(r"[/\\]", relpath)
    if any(p == ".." for p in parts):
        raise ValueError(f"parent component in path: {relpath!r}")
    if re.match(r"^[A-Za-z]:", relpath):
        raise ValueError(f"drive prefix in path: {relpath!r}")
    dest = (root / relpath).resolve()
    if not dest.is_relative_to(root):
        raise ValueError(f"path escapes destination: {relpath!r}")
    return dest


class Asar:
    def __init__(self, path: str) -> None:
        self.path = path
        with open(path, "rb") as fh:
            head = fh.read(16)
            if len(head) < 16:
                raise ValueError("file too small to be an asar")
            pickle_size, header_size, json_len_field, json_size = struct.unpack("<IIII", head)
            # Pickle framing: [4][headerSize][payloadSize][jsonSize][json...].
            # payloadSize covers the 4-byte jsonSize field plus the (4-byte
            # aligned) JSON; headerSize covers that pickle plus its own 4-byte
            # payload-size prefix. Validate all fields so a malformed header
            # cannot make us read arbitrary bytes.
            if pickle_size != 4:
                raise ValueError(f"bad asar header magic: {pickle_size} (expected 4)")
            if json_size <= 0:
                raise ValueError(f"bad asar JSON size: {json_size}")
            if not (4 + json_size <= json_len_field <= 4 + json_size + 3):
                raise ValueError(
                    f"bad asar pickle payload size {json_len_field} for {json_size} JSON bytes"
                )
            if header_size < 4 + json_len_field or json_size > header_size:
                raise ValueError(
                    f"bad asar header size {header_size} for {json_size} JSON bytes"
                )
            self.file_size = os.fstat(fh.fileno()).st_size
            self.data_offset = 8 + header_size
            if self.data_offset > self.file_size:
                raise ValueError("asar header runs past the end of the file")
            raw = fh.read(json_size)
        try:
            header = json.loads(raw.decode("utf-8"))
        except (UnicodeError, ValueError) as exc:
            raise ValueError(f"invalid asar header JSON: {exc}") from exc
        if not isinstance(header, dict) or not isinstance(header.get("files"), dict):
            raise ValueError("asar header has no 'files' map")
        self.header = header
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
        try:
            offset = int(entry["offset"])
            size = int(entry["size"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid asar entry {relpath!r}: {exc}") from exc
        if offset < 0 or size < 0:
            raise ValueError(f"negative offset/size in asar entry {relpath!r}")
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
        skipped: list[str] = []
        for path, entry in self.entries():
            if not matches_prefix(path, prefix):
                continue
            if "files" in entry:
                continue
            if entry.get("unpacked"):
                skipped.append(path)
                continue
            dest = safe_dest(dest_root, path)
            self.extract(path, str(dest))
            n += 1
        if skipped:
            print(
                f"WARNING: skipped {len(skipped)} 'unpacked' entry/entries "
                f"(e.g. {skipped[0]}); those files live next to the asar in "
                "app.asar.unpacked/ and are not in this archive",
                file=sys.stderr,
            )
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
        if not matches_prefix(path, prefix):
            continue
        try:
            size = int(entry.get("size", 0))
        except (TypeError, ValueError):
            size = 0
        total += size
        count += 1
        flags = " [unpacked]" if entry.get("unpacked") else ""
        print(f"{size:>12,}  {path}{flags}")
    print(f"\n{count} files, {total:,} bytes", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
