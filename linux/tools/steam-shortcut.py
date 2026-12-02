#!/usr/bin/env python3
"""Add a non-Steam shortcut for the Linux port of Crosshair X.

Why: the original Crosshair X is a Windows build (CrosshairX.exe) which does not
run on Linux, yet Steam still shows it in the library. So that the Play button
opens the port, a non-Steam shortcut with the same AppID 1366800 is added.

CAUTION: Steam keeps shortcuts.vdf in memory and rewrites the file on exit. If
the file is edited while Steam is running, the edit is lost. The script therefore
requires Steam to be closed and checks that before writing.

The file format is Valve binary KeyValues. The key point: this format has two
byte type values that look alike, and a parser mistake silently corrupts the
file. So a mandatory check runs before writing: the file is parsed and
serialised back, and the result is compared byte for byte with the original. If
it does not match, nothing is written.

Usage:
    python3 linux/tools/steam-shortcut.py --show
    python3 linux/tools/steam-shortcut.py --add
    python3 linux/tools/steam-shortcut.py --remove "Crosshair X (Linux)"
    python3 linux/tools/steam-shortcut.py --show --profile ~/.local/share/Steam/userdata/123/config
"""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

# Valve KeyValues (binary) format constants.
T_OBJECT = 0x00
T_STRING = 0x01
T_INT32 = 0x02
T_FLOAT = 0x03
T_PTR = 0x04
T_WSTRING = 0x05
T_COLOR = 0x06
T_UINT64 = 0x07
T_END = 0x08
T_INT64 = 0x0A
T_END_ALT = 0x0B

# Types with a fixed size after name\0.
SIZED = {T_INT32: 4, T_FLOAT: 4, T_PTR: 4, T_COLOR: 4, T_UINT64: 8, T_INT64: 8}


def read_cstr(buf: bytes, pos: int) -> tuple[str, int]:
    end = buf.index(b"\x00", pos)
    return buf[pos:end].decode("utf-8", "replace"), end + 1


def parse(buf: bytes, pos: int = 0):
    """Parse one element. Returns (type, value, new position)."""
    t = buf[pos]
    pos += 1
    if t in (T_END, T_END_ALT):
        return t, None, pos
    if t == T_OBJECT:
        name, pos = read_cstr(buf, pos)
        items = []
        while True:
            itype, value, pos = parse(buf, pos)
            if itype in (T_END, T_END_ALT):
                break
            items.append((itype, value))
        return (t, (name, items), pos)
    name, pos = read_cstr(buf, pos)
    if t == T_STRING:
        # The difference from standard KeyValues: in shortcuts.vdf strings are
        # stored WITHOUT a 4-byte length, simply up to the null terminator.
        # Verified on a real file: after "AppName\0" comes "Unrailed2.exe\0"
        # directly, with no byte count. Values are also often additionally
        # wrapped in quotes (for example Exe = "\"...\""), and the quotes are
        # part of the data, they must not be stripped.
        end = buf.index(b"\x00", pos)
        data = buf[pos:end]
        pos = end + 1
        return (t, (name, data.decode("utf-8", "replace")), pos)
    if t == T_WSTRING:
        n = struct.unpack("<i", buf[pos : pos + 4])[0]
        pos += 4 + n * 2 + 2
        return (t, (name, ""), pos)
    if t in SIZED:
        raw_val = buf[pos : pos + SIZED[t]]
        pos += SIZED[t]
        if t == T_INT32:
            val = struct.unpack("<i", raw_val)[0]
        else:
            val = int.from_bytes(raw_val, "little")
        return (t, (name, val), pos)
    raise ValueError(f"unknown type {t:#04x} at position {pos - 1}")


def serialize(node, out: bytearray) -> None:
    t = node[0]
    if t in (T_END, T_END_ALT):
        out.append(t)
        return
    if t == T_OBJECT:
        name, items = node[1]
        out.append(T_OBJECT)
        out += name.encode("utf-8") + b"\x00"
        for it in items:
            serialize(it, out)
        out.append(T_END)
        return
    name, value = node[1]
    out.append(t)
    out += name.encode("utf-8") + b"\x00"
    if t == T_STRING:
        data = (value or "").encode("utf-8")
        out += data + b"\x00"
    elif t in SIZED:
        if t == T_INT32:
            out += struct.pack("<i", value if isinstance(value, int) else 0)
        else:
            out += b"\x00" * SIZED[t]


def steam_pid() -> int | None:
    """The PID of the main Steam process, if it is running."""
    try:
        out = subprocess.run(["pgrep", "-x", "steam"], capture_output=True, text=True, timeout=5).stdout
        pids = [int(x) for x in out.split()]
        return pids[0] if pids else None
    except Exception:
        return None


def steam_root_candidates() -> list[pathlib.Path]:
    """Discovery roots, aligned with linux/tools/steam_path.py.

    Covers XDG_DATA_HOME, the classic ~/.local/share/Steam, the ~/.steam
    symlink farm, STEAM_DIR and Flatpak. Roots are de-duplicated by resolved
    path because ~/.steam/steam, ~/.local/share/Steam and the Flatpak paths
    often point at the same Steam installation.
    """
    home = pathlib.Path(os.path.expanduser("~"))
    xdg = pathlib.Path(os.environ.get("XDG_DATA_HOME", home / ".local/share"))
    cands: list[pathlib.Path] = []
    env = os.environ.get("STEAM_DIR")
    if env:
        cands.append(pathlib.Path(env).expanduser())
    cands += [
        xdg / "Steam",
        home / ".local/share/Steam",
        home / ".steam/root",
        home / ".steam/steam",
        home / ".steam",
        home / ".var/app/com.valvesoftware.Steam/data/Steam",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
    ]
    seen: set[str] = set()
    out: list[pathlib.Path] = []
    for c in cands:
        try:
            key = str(c.resolve())
        except OSError:
            key = str(c)
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def profile_dirs() -> list[pathlib.Path]:
    """All userdata/<id>/config dirs under the discovery roots."""
    out: list[pathlib.Path] = []
    seen: set[str] = set()
    for root in steam_root_candidates():
        for cfg in sorted((root / "userdata").glob("*/config")):
            if not cfg.is_dir():
                continue
            key = str(cfg.resolve())
            if key not in seen:
                seen.add(key)
                out.append(cfg)
    return out


def shortcuts_path(profile: pathlib.Path | None = None) -> pathlib.Path:
    """Locate shortcuts.vdf. Never guess when several profiles are available."""
    if profile is not None:
        p = pathlib.Path(profile).expanduser()
        if not p.is_dir():
            sys.exit(f"Error: Steam profile directory not found: {p}")
        return p / "shortcuts.vdf"
    dirs = profile_dirs()
    if not dirs:
        roots = ", ".join(str(r) for r in steam_root_candidates())
        sys.exit(f"Error: no Steam userdata/*/config found. Looked under: {roots}")
    if len(dirs) > 1:
        listed = "\n".join(f"  - {d}" for d in dirs)
        sys.exit(
            "Error: multiple Steam profiles found; refusing to guess which one "
            "is active:\n" + listed + "\n"
            "Re-run with --profile <that userdata/<id>/config directory>."
        )
    return dirs[0] / "shortcuts.vdf"


def build_entry(app_name: str, exe: str, start_dir: str, app_id: int, icon: str) -> tuple:
    """Assemble a shortcut entry in Steam's format."""
    entry: list[tuple] = [
        (T_INT32, ("appid", app_id)),
        (T_STRING, ("AppName", app_name)),
        (T_STRING, ("Exe", exe)),
        (T_STRING, ("StartDir", start_dir)),
        (T_STRING, ("icon", icon)),
        (T_STRING, ("ShortcutPath", "")),
        (T_STRING, ("LaunchOptions", "")),
        (T_INT32, ("IsHidden", 0)),
        (T_INT32, ("AllowDesktopConfig", 1)),
        (T_INT32, ("AllowOverlay", 1)),
        (T_INT32, ("OpenVR", 0)),
        (T_INT32, ("Devkit", 0)),
        (T_STRING, ("DevkitGameID", "")),
        (T_INT32, ("DevkitOverrideAppID", 0)),
        (T_INT32, ("LastPlayTime", 0)),
        (T_INT32, ("FlatpakAppID", 0)),
        (T_STRING, ("tags", "")),
    ]
    return (T_OBJECT, ("", entry))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--add", action="store_true", help="add a shortcut")
    ap.add_argument("--remove", metavar="NAME", help="remove a shortcut by name")
    ap.add_argument("--rename", nargs=2, metavar=("OLD", "NEW"),
                    help="rename a shortcut")
    ap.add_argument("--show", action="store_true", help="list existing shortcuts")
    ap.add_argument("--profile", metavar="DIR", default=None,
                    help="userdata/<id>/config to use when several profiles exist")
    args = ap.parse_args()

    path = shortcuts_path(pathlib.Path(args.profile) if args.profile else None)
    if not path.is_file():
        print(f"File not found: {path}\nMost likely there are no shortcuts yet, "
              f"Steam creates the file after the first one is added through the UI.")
        return 1

    raw = path.read_bytes()

    # Mandatory parser check: the round trip has to produce the same bytes.
    try:
        root_t, root_val, consumed = parse(raw)
        buf = bytearray()
        serialize((root_t, root_val), buf)
        # Steam writes one extra T_END byte after the root object. Without
        # accounting for it the round trip will not match and the check will
        # refuse to write.
        tail = raw[consumed:]
        if tail not in (b"", b"\x08"):
            sys.exit(f"Error: unexpected bytes at the end of the file: {tail.hex()}")
        buf += tail
    except Exception as exc:
        sys.exit(f"Error: could not parse {path}: {exc}")
    if bytes(buf) != raw:
        n = sum(1 for a, b in zip(buf, raw) if a != b)
        sys.exit(
            f"Error: round trip did not match ({n} differing bytes).\n"
            f"Writing stopped so the Steam shortcut list is not damaged."
        )
    print(f"  round trip OK ({len(raw)} bytes)")

    t = root_t
    root_name, items = root_val

    if args.show or not (args.add or args.remove or args.rename):
        print(f"  {path}")
        print(f"  existing shortcuts: {len(items)}")
        for t2, (name, fields) in items:
            d = {k: v for tt, (k, v) in [(f[0], f[1]) for f in fields]}
            print(f"    - {d.get('AppName')}  (appid={d.get('appid')})  exe={d.get('Exe')}")
        return 0

    pid = steam_pid()
    if pid:
        sys.exit(
            f"Error: Steam is running (PID {pid}).\n"
            f"It will rewrite {path.name} on exit and the edit will be lost.\n"
            f"Close Steam and retry."
        )

    if args.add:
        root = pathlib.Path(__file__).resolve().parent.parent.parent
        exe_path = root / "steam-launch.sh"
        start_dir = root
        icon_path = root / "app/resources/logo.png"
        for p in (exe_path,):
            if not p.is_file():
                sys.exit(f"Error: launch file not found: {p}")
            if not os.access(p, os.X_OK):
                sys.exit(f"Error: file is not executable: {p}\n  chmod +x {p}")
        # Steam wraps paths in quotes, so follow that convention and let its
        # parsing not depend on the path having no spaces.
        exe = f'"{exe_path}"'
        start_dir = f'"{start_dir}"'
        icon = f'"{icon_path}"'
        name = "Crosshair X (Linux)"
        if any(any(f[0] == T_STRING and f[1][0] == "AppName" and f[1][1] == name
                   for f in it[1][1]) for it in items):
            print(f"  shortcut '{name}' already exists")
            return 0
        items.append(build_entry(name, exe, start_dir, 1366800, icon))
        print(f"  adding shortcut '{name}'")
        print(f"    exe:  {exe}")
        print(f"    icon: {icon}")

    elif args.remove:
        target = args.remove
        before = len(items)
        items[:] = [i for i in items
                    if not any(f[0] == T_STRING and f[1][0] == "AppName" and f[1][1] == target
                               for f in i[1][1])]
        if len(items) == before:
            print(f"  shortcut '{target}' not found")
            return 1
        print(f"  removed shortcut '{target}'")

    elif args.rename:
        old, new = args.rename
        done = False
        for i, it in enumerate(items):
            # An element looks like (T_STRING, ("AppName", "old name")).
            # Tuples are immutable, so the field is replaced as a whole rather
            # than by index inside the inner tuple.
            for j, f in enumerate(it[1][1]):
                if f[0] == T_STRING and f[1][0] == "AppName" and f[1][1] == old:
                    fields = list(it[1][1])
                    fields[j] = (T_STRING, ("AppName", new))
                    items[i] = (T_OBJECT, (it[1][0], fields))  # preserve shortcut ordinal key
                    done = True
        if not done:
            sys.exit(f"shortcut '{old}' not found")
        print(f"  '{old}' -> '{new}'")

    # Rebuild the file: the last element is the T_END of the root object.
    new = bytearray()
    serialize((t, (root_name, items)), new)
    new.append(T_END)

    # validate what we are about to write: parse + serialize it back
    try:
        check_t, check_v, consumed = parse(bytes(new))
        rebuilt = bytearray()
        serialize((check_t, check_v), rebuilt)
        rebuilt += bytes(new)[consumed:]
        if bytes(rebuilt) != bytes(new):
            sys.exit("Error: rebuilt shortcuts.vdf did not round trip; nothing written.")
    except Exception as exc:
        sys.exit(f"Error: could not validate rebuilt file: {exc}")

    pid = steam_pid()
    if pid:
        sys.exit(f"Error: Steam started (PID {pid}) before write; nothing written.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ") + f"-{os.getpid()}"
    bak = path.with_name(path.name + ".bak-" + stamp)
    shutil.copy2(path, bak)

    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(bytes(new))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        shutil.copy2(bak, path)
        raise
    print(f"  wrote {path} ({len(new)} bytes)")
    print(f"  backup: {bak}")
    print(f"  shortcuts total: {len(items)}")
    print("\n  Start Steam now, the shortcut will appear in the library.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
