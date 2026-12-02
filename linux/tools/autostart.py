#!/usr/bin/env python3
"""Manage XDG autostart for the Crosshair X Linux port.

Port-level autostart: launch the port at login by writing a standard
freedesktop `.desktop` file into ~/.config/autostart/. This does NOT rely on
the application's own autostart (which on this port reads an empty `winreg`
shim and cannot work); it simply asks the session to run run.sh on login.

Nothing is enabled silently: you must run --install. Works on Linux desktops
that honour XDG autostart (GNOME, KDE, Sway/Hyprland via your session's
autostart, XFCE, ...). On bare tiling WMs with no XDG autostart service, add
`exec run.sh` to your compositor config instead; this file then does nothing.

Usage:
    python3 linux/tools/autostart.py --show      # status + file contents
    python3 linux/tools/autostart.py --install   # write ~/.config/autostart/crosshair-x.desktop
    python3 linux/tools/autostart.py --remove    # remove it
    python3 linux/tools/autostart.py --exec PATH # use a specific run.sh/launcher
    python3 linux/tools/autostart.py --dry-run   # show file, write nothing

Not Steam autostart and not a DRM/licensing change; it only launches the app.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent  # port repo root
AUTOSTART_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart"
DESKTOP_NAME = "crosshair-x.desktop"
APP_NAME = "Crosshair X"


def default_exec() -> Path:
    # prefer steam-launch.sh? no: plain run.sh for autostart; user can --exec.
    return ROOT / "run.sh"


def default_icon() -> Path:
    return ROOT / "app" / "resources" / "logo.png"


def _quote(path: Path | str, for_exec: bool = False) -> str:
    """Quote/escape a path for a desktop entry value.

    Freedesktop Exec values go through an additional escape layer: backslash,
    double quote, dollar and backtick must be escaped and a literal '%' is
    written as '%%'. A quoted path containing '$HOME' or a backtick must not be
    expanded by the session when it launches the port.
    """
    s = str(path)
    if for_exec:
        escaped = (
            s.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("$", "\\$")
            .replace("`", "\\`")
            .replace("%", "%%")
        )
        if escaped != s or any(c.isspace() for c in s):
            return f'"{escaped}"'
        return s
    if any(c in s for c in ' \t"\'\\$`'):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return s


def render(exec_path: Path, icon: Path) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "Comment=Crosshair X Linux port - overlay crosshair\n"
        f"Exec={_quote(exec_path, for_exec=True)}\n"
        f"TryExec={_quote(exec_path, for_exec=True)}\n"
        f"Icon={_quote(icon)}\n"
        "Terminal=false\n"
        "Categories=Game;Utility;\n"
        "X-GNOME-Autostart-enabled=true\n"
        "X-GNOME-Autostart-Delay=5\n"
        "StartupNotify=false\n"
        "NoDisplay=false\n"
        "Hidden=false\n"
    )


def target_path() -> Path:
    return AUTOSTART_DIR / DESKTOP_NAME


def backup_path(dest: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ") + f"-{os.getpid()}"
    return dest.with_name(dest.name + ".bak-" + stamp)


def install(dest: Path, content: str) -> None:
    """Back up once, then write atomically; a failure leaves the old file intact."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if dest.is_file() and not list(dest.parent.glob(dest.name + ".bak-*")):
        backup = backup_path(dest)
        shutil.copy2(dest, backup)
        print(f"backup: {backup}")
    fd, tmp = tempfile.mkstemp(prefix=dest.name + ".", suffix=".tmp", dir=dest.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, dest)
        os.chmod(dest, 0o755)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        if backup is not None and backup.is_file() and not dest.is_file():
            shutil.copy2(backup, dest)
        raise


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true", help="write the autostart .desktop")
    ap.add_argument("--remove", action="store_true", help="remove the autostart .desktop")
    ap.add_argument("--show", action="store_true", help="show status + file contents")
    ap.add_argument("--dry-run", action="store_true", help="print file, write nothing")
    ap.add_argument("--exec", dest="exec_path", default=None,
                    help="launcher to run (default: <repo>/run.sh)")
    args = ap.parse_args()

    exec_path = Path(args.exec_path).expanduser() if args.exec_path else default_exec()
    icon = default_icon()
    dest = target_path()
    content = render(exec_path, icon)

    if not any([args.install, args.remove, args.show, args.dry_run]):
        args.show = True

    if args.dry_run:
        print(f"# would write {dest}\n{content}", end="")
        return 0

    if args.remove:
        if dest.is_file():
            dest.unlink()
            print(f"removed {dest}")
        else:
            print(f"not present: {dest}")
        return 0

    if args.install:
        if not exec_path.exists():
            print(f"WARNING: launcher not found yet: {exec_path}\n"
                  f"  (run ./install.sh first; autostart would fail at login)",
                  file=sys.stderr)
        if not os.access(exec_path, os.X_OK) and exec_path.exists():
            try:
                exec_path.chmod(0o755)
            except OSError:
                print(f"note: could not chmod +x {exec_path}", file=sys.stderr)
        install(dest, content)
        print(f"wrote {dest}")
        print("enabled; will run at next login. remove with --remove.")
        return 0

    # show
    print(f"autostart file: {dest}")
    print(f"present: {dest.is_file()}")
    print(f"launcher: {exec_path} (exists={exec_path.exists()})")
    if dest.is_file():
        print("--- contents ---")
        print(dest.read_text(encoding="utf-8"), end="")
    print("\nhint: on tiling WMs without XDG autostart, add `exec " + str(exec_path) + "` to your compositor.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
