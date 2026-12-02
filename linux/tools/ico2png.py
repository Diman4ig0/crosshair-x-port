#!/usr/bin/env python3
"""Extract an icon from .ico to .png for the Linux port of Crosshair X.

Why: the application reads the tray and menu window icon from logo.ico, which
ships in the resources of the original Windows build. An .ico file is a container
with several size variants, and Electron on Linux cannot read it:
nativeImage.createFromPath() returns an empty image (verified: isEmpty() === true,
size 0x0). The reason is that the 16..192 pixel variants inside are stored as
BMP, and only the variant already packed as PNG is supported.

This script takes the largest PNG variant and writes it next to it as logo.png.
The original logo.ico is left unchanged: patch 0004 picks the format per platform,
so on Windows the application still uses the .ico.

The directory entries are untrusted: offsets/sizes are bounds-checked and the
selected PNG must have a complete chunk stream ending in IEND. Output is written
atomically, so a bad icon can never truncate an existing logo.png.

Usage:
    python3 linux/tools/ico2png.py [input.ico] [-o output.png]
"""

from __future__ import annotations

import argparse
import os
import pathlib
import struct
import sys
import tempfile

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def entries(data: bytes) -> list[tuple[int, int, int, int, str]]:
    """Parse the .ico directory: (width, height, size, offset, format)."""
    if data[:4] != b"\x00\x00\x01\x00":
        sys.exit("Error: this is not an .ico (no ICONDIR signature).")
    count = struct.unpack("<H", data[4:6])[0]
    out = []
    for i in range(count):
        off = 6 + i * 16
        if off + 16 > len(data):
            sys.exit(f"Error: entry #{i} runs past the end of the file.")
        width = data[off] or 256        # 0 in the directory means 256
        height = data[off + 1] or 256
        size = struct.unpack("<I", data[off + 8 : off + 12])[0]
        doff = struct.unpack("<I", data[off + 12 : off + 16])[0]
        if doff < 0 or size < len(PNG_SIG):
            sys.exit(f"Error: entry #{i} has invalid offset/size ({doff}/{size}).")
        if doff + size > len(data):
            sys.exit(
                f"Error: entry #{i} data ({doff}..{doff + size}) runs past "
                f"the end of the file ({len(data)} bytes)."
            )
        # The slice has to be the same length as PNG_SIG: comparing 4 bytes
        # against an 8-byte constant always gives False, and every variant is
        # then wrongly marked as BMP.
        sig = data[doff : doff + len(PNG_SIG)]
        kind = "PNG" if sig == PNG_SIG else "DIB(BMP)"
        out.append((width, height, size, doff, kind))
    return out


def valid_png(data: bytes) -> bool:
    """True for a structurally complete PNG (signature + chunks through IEND)."""
    if not data.startswith(PNG_SIG):
        return False
    pos = len(PNG_SIG)
    while pos + 12 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        kind = data[pos + 4 : pos + 8]
        end = pos + 12 + length  # length + type + data + CRC
        if end > len(data):
            return False
        if kind == b"IEND":
            return length == 0 and end == len(data)
        pos = end
    return False


def pick(items: list[tuple[int, int, int, int, str]]) -> tuple[int, int, int, int, str]:
    """Choose the largest PNG variant. BMP does not work, Electron cannot read it."""
    pngs = [it for it in items if it[4] == "PNG"]
    if pngs:
        return max(pngs, key=lambda it: it[0] * it[1])
    raise SystemExit(
        "Error: no PNG variant inside the .ico.\n"
        "Such a file has to be converted from BMP first (ImageMagick:\n"
        "  convert logo.ico logo.png), it cannot be reproduced by hand."
    )


def atomic_write(dst: pathlib.Path, data: bytes) -> None:
    """Write to a temp file in the same directory, then replace atomically."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=dst.name + ".", suffix=".tmp", dir=dst.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, dst)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?", default="app/resources/logo.ico",
                    help="path to the .ico (default app/resources/logo.ico)")
    ap.add_argument("-o", "--output", help="path to the .png (default next to the input)")
    args = ap.parse_args()

    src = pathlib.Path(args.input)
    if not src.is_file():
        sys.exit(f"Error: file not found: {src}")

    dst = pathlib.Path(args.output) if args.output else src.with_suffix(".png")
    data = src.read_bytes()
    items = entries(data)

    print(f"  {src}: {len(items)} variants")
    for w, h, size, doff, kind in items:
        print(f"    {w:3}x{h:<3} {size:6} bytes @ {doff:6}  {kind}")

    w, h, size, doff, kind = pick(items)
    if kind != "PNG":
        sys.exit("Error: the selected variant is not PNG.")
    png = data[doff : doff + size]
    if not valid_png(png):
        sys.exit("Error: the extracted data is not a complete PNG (signature/IEND check failed).")

    atomic_write(dst, png)
    print(f"  wrote {dst}: {len(png)} bytes ({w}x{h})")
    print("  Apply patches/0004-icon-format-linux so the application picks this file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
