#!/usr/bin/env python3
"""Steam path discovery for the Crosshair X Linux port.

Priority #1 for easy installation: find Steam, its libraries (incl. separate
library folders from libraryfolders.vdf), and the user's own purchased
Crosshair X + app.asar, reliably and read-only. No network. No piracy; it only
locates files you already have.

This is PORT-LEVEL discovery used to make `install.sh` / the TUI work with
zero configuration. It is NOT the same as the application's own Steam-path
lookup: inside Crosshair X the app reads SteamPath via `winreg`, and the
`winreg` shim here returns empty, so app-level Steam integration is separate
(see STATUS.md). We do not modify Steam.

VDF: minimal, robust scanner for `"path"` / `"appid"` / `"name"` /
`"installdir"` in Valve KeyValues (handles quotes + escaped backslashes; not a
full VDF parser; safe on non-ASCII).

Usage:
    python3 linux/tools/steam_path.py root
    python3 linux/tools/steam_path.py libraries
    python3 linux/tools/steam_path.py steamapps
    python3 linux/tools/steam_path.py crosshairx
    python3 linux/tools/steam_path.py app-asar
    python3 linux/tools/steam_path.py json
    python3 linux/tools/steam_path.py app-asar --quiet   # path only, no warnings
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

CROSSHAIRX_DIRNAME = "CrosshairX"


def home() -> Path:
    return Path(os.path.expanduser("~"))


def xdg_data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME", home() / ".local/share"))


def vdf_values(text: str, key: str) -> list[str]:
    """Find `"key" "value"` pairs in Valve KeyValues text. Robust on non-ASCII."""
    needle = f'"{key}"'
    out: list[str] = []
    i = 0
    n = len(text)
    while True:
        idx = text.find(needle, i)
        if idx < 0:
            break
        j = idx + len(needle)
        # skip whitespace
        while j < n and text[j].isspace():
            j += 1
        if j < n and text[j] == '"':
            j += 1
            val_chars: list[str] = []
            while j < n:
                c = text[j]
                if c == "\\" and j + 1 < n:
                    nxt = text[j + 1]
                    if nxt == "\\":
                        val_chars.append("\\")
                        j += 2
                        continue
                    if nxt == '"':
                        val_chars.append('"')
                        j += 2
                        continue
                    val_chars.append(c)
                    j += 1
                    continue
                if c == '"':
                    break
                val_chars.append(c)
                j += 1
            out.append("".join(val_chars))
        i = max(j, idx + len(needle))
    return out


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def steam_root_candidates() -> list[Path]:
    h = home()
    xdg = xdg_data_home()
    cands: list[Path] = []
    env = os.environ.get("STEAM_DIR")
    if env:
        cands.append(Path(env))
    cands += [
        xdg / "Steam",
        h / ".local/share/Steam",
        h / ".steam/root",
        h / ".steam/steam",
        h / ".steam",
        h / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        h / ".var/app/com.valvesoftware.Steam/data/Steam",
    ]
    return cands


def steam_root() -> Path | None:
    for c in steam_root_candidates():
        if not c.is_dir():
            continue
        if (c / "steamapps").is_dir() or (c / "userdata").is_dir() \
                or (c / "libraryfolders.vdf").is_file() \
                or (c / "steamapps/libraryfolders.vdf").is_file() \
                or (c / "config").is_dir():
            return c
    for c in steam_root_candidates():
        if c.is_dir():
            return c
    return None


def libraryfolders_files(root: Path) -> list[Path]:
    return [p for p in (root / "steamapps/libraryfolders.vdf", root / "libraryfolders.vdf") if p.is_file()]


def steam_libraries() -> list[Path]:
    libs: list[Path] = []
    seen: set[str] = set()

    def add(p: Path) -> None:
        if not p.is_dir():
            return
        key = str(p.resolve()) if p.exists() else str(p)
        if key not in seen:
            seen.add(key)
            libs.append(p)

    root = steam_root()
    if root:
        for vdf in libraryfolders_files(root):
            for raw in vdf_values(_read(vdf), "path"):
                add(Path(raw))
        add(root)
    return libs


def steamapps_dirs() -> list[Path]:
    out: list[Path] = []
    seen: set[str] = set()
    for lib in steam_libraries():
        for p in (lib, lib / "steamapps"):
            if not p.is_dir():
                continue
            key = str(p.resolve())
            if key not in seen:
                seen.add(key)
                out.append(p)
    return out


def find_crosshairx() -> Path | None:
    for apps in steamapps_dirs():
        cand = apps / "common" / CROSSHAIRX_DIRNAME
        if cand.is_dir():
            return cand
    return None


def find_app_asar() -> Path | None:
    for apps in steamapps_dirs():
        cand = apps / "common" / CROSSHAIRX_DIRNAME / "resources" / "app.asar"
        if cand.is_file():
            return cand
    return None


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--quiet"]
    quiet = "--quiet" in sys.argv[1:]
    cmd = args[0] if args else "json"

    if cmd == "root":
        r = steam_root()
        if r:
            print(r)
        return 0 if r else 1
    if cmd == "libraries":
        for p in steam_libraries():
            print(p)
        return 0
    if cmd == "steamapps":
        for p in steamapps_dirs():
            print(p)
        return 0
    if cmd == "crosshairx":
        p = find_crosshairx()
        if p:
            print(p)
        return 0 if p else 1
    if cmd == "app-asar":
        p = find_app_asar()
        if p:
            print(p)
        elif not quiet:
            print("app.asar not found (is Crosshair X installed in Steam?)", file=sys.stderr)
        return 0 if p else 1

    root = steam_root()
    data = {
        "steam_root": str(root) if root else None,
        "libraries": [str(p) for p in steam_libraries()],
        "steamapps": [str(p) for p in steamapps_dirs()],
        "crosshairx": (str(find_crosshairx()) if find_crosshairx() else None),
        "app_asar": (str(find_app_asar()) if find_app_asar() else None),
    }
    print(json.dumps(data, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
