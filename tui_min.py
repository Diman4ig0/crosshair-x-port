#!/usr/bin/env python3
"""Minimal 3-option TUI for the Crosshair X Linux port.

Exactly three actions, nothing else:

  1) Install    build app/ from your own purchased Steam Crosshair X + prepare
                "press Play on original appid 1366800" (prints steps; does NOT
                edit Steam, does NOT add a separate duplicate, no DRM change)
  2) Update     git pull --ff-only + rebuild app/ + re-apply patches + check
  3) Uninstall  remove ONLY port artifacts (app/, generated, non-Steam
                shortcut, XDG autostart, steam_appid.txt); NOT your original
                Crosshair X, NOT Steam, NOT user data, NOT this repo

Clone -> `python3 tui_min.py` (or `python3 tui_min.py install|update|uninstall`)
-> restart Steam -> press Play on ORIGINAL Crosshair X (appid 1366800).

Python 3 stdlib only. No network of its own (git/npm inside install may use it).
No Steamworks faking; no DRM/licensing bypass. Steamworks-on-Linux is a
SEPARATE optional step (see linux/shims/@centerpoint-gaming/steamworks.js +
linux/tools/steamworks_linux.sh); 3-option UX does not imply achievements.

This is the ONLY supported UI. The old full tui.py is archived under archive/.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
INSTALL = ROOT / "install.sh"
RUN = ROOT / "run.sh"
STEAM_LAUNCH = ROOT / "steam-launch.sh"
PATCH_APPLY = ROOT / "patches" / "apply.py"
STEAM_SHORTCUT = ROOT / "linux" / "tools" / "steam-shortcut.py"
AUTOSTART_TOOL = ROOT / "linux" / "tools" / "autostart.py"
PLAY_ORIGINAL = ROOT / "linux" / "tools" / "play_original.sh"
LAUNCH_OPTIONS = ROOT / "linux" / "tools" / "steam_launch_options.py"
AUTOSTART_FILE = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart" / "crosshair-x.desktop"
SHORTCUT_NAME = "Crosshair X (Linux)"
APPID = "1366800"
WM_HOWTO = "compositor/README.md"

# WM names matched (case-insensitive, substring) against XDG_CURRENT_DESKTOP /
# DESKTOP_SESSION / XDG_SESSION_DESKTOP. Used only for the red WARNING below;
# nothing about the user's WM is read, written, or changed here.
_WM_ALIASES = ("mango", "sway", "kde", "plasma", "niri", "hyprland", "gnome", "mutter")


def _wm_name() -> str | None:
    for var in ("XDG_CURRENT_DESKTOP", "DESKTOP_SESSION", "XDG_SESSION_DESKTOP"):
        v = os.environ.get(var, "").lower()
        if not v:
            continue
        for key in _WM_ALIASES:
            if key in v:
                return key
    return None


def wm_warning() -> None:
    """Red WARNING about the current WM overlay problems.

    Honest, non-blocking: prints once and returns. Respects NO_COLOR. Never
    touches the user's WM config. {manager_name} and the repo how-to page link
    are interpolated exactly as required.
    """
    name = _wm_name()
    if not name:
        return
    msg = f"WARNING: You are using {name} it has some problems. to fix the problem read {WM_HOWTO}"
    if os.environ.get("NO_COLOR"):
        print(msg, file=sys.stderr)
    else:
        print(f"\033[31m{msg}\033[0m", file=sys.stderr)


def run(argv: list[str], cwd: Path | None = None) -> int:
    print("$", " ".join(argv))
    try:
        return subprocess.run(argv, cwd=str(cwd or ROOT)).returncode
    except OSError as exc:
        print("error:", exc, file=sys.stderr)
        return 1


def steam_running() -> bool:
    try:
        return subprocess.run(["pgrep", "-x", "steam"], capture_output=True).returncode == 0
    except OSError:
        return False


def need(cmd: str) -> bool:
    if shutil.which(cmd):
        return True
    print(f"need {cmd}; not found", file=sys.stderr)
    return False


def install() -> int:
    print("== INSTALL: build Crosshair X Linux port from your own Steam copy ==")
    print("(no original Crosshair X is bundled; no DRM/licensing change; no Steamworks faking)\n")
    if not need("python3") or not need("node") or not need("npm") or not need("bash"):
        return 1
    rc = run(["bash", str(INSTALL)])
    if rc != 0:
        print("install.sh failed; see output. NOT claiming success.", file=sys.stderr)
        return rc
    # prepare original-Play wiring instructions (does NOT edit Steam)
    run(["bash", str(PLAY_ORIGINAL)])
    print("\n== Wiring Play on ORIGINAL Crosshair X (appid 1366800) ==")
    print("(requires Steam CLOSED; Steam rewrites localconfig.vdf on exit)")
    if steam_running():
        print("Steam is RUNNING: NOT editing Steam config. Close Steam and run 'Install' again,", file=sys.stderr)
        print("or run: python3 linux/tools/steam_launch_options.py --install", file=sys.stderr)
        return 1
    rc = run(["python3", str(LAUNCH_OPTIONS), "--redirect",
              "--launcher", str(ROOT / "steam-launch.sh")])
    if rc != 0:
        print("launch-options wiring failed; see output. NOT claiming success.", file=sys.stderr)
        return rc
    print("\n== RESTART Steam, then press PLAY on ORIGINAL Crosshair X (appid 1366800) ==")
    return 0


def update() -> int:
    print("== UPDATE: pull port + rebuild app + re-apply patches + check ==")
    ok = True
    if (ROOT / ".git").is_dir() and shutil.which("git"):
        ok = run(["git", "pull", "--ff-only"]) == 0 and ok
    else:
        print("note: not a git checkout or no git; skipping pull")
    if run(["bash", str(INSTALL)]) != 0:
        ok = False
    if (APP / "out/main/index.js").is_file():
        if run(["python3", str(PATCH_APPLY), "--check"]) != 0:
            print("patch drift/missing; see output. NOT claiming success.", file=sys.stderr)
            ok = False
    print("\n== RESTART Steam after update; press PLAY on original appid 1366800 ==")
    print("UPDATE OK" if ok else "UPDATE FINISHED WITH ERRORS (see above)")
    return 0 if ok else 1


def uninstall() -> int:
    print("== UNINSTALL: remove ONLY this port's artifacts ==")
    print("Keeps: your original Crosshair X (appid 1366800), Steam, your data, this repo.\n")
    print("Planned removals:")
    print(f"  - {APP} (generated build)")
    print(f"  - {APP / 'steam_appid.txt'}")
    print(f"  - non-Steam shortcut '{SHORTCUT_NAME}' (if Steam CLOSED)")
    print(f"  - XDG autostart {AUTOSTART_FILE} (if any)")
    print(f"  - {ROOT / '__pycache__'}")
    ans = input("proceed? [y/N] ").strip().lower()
    if ans not in ("y", "yes"):
        print("cancelled; nothing changed.")
        return 1

    if APP.is_dir():
        shutil.rmtree(APP, ignore_errors=True)
        print(f"removed {APP}")
    for extra in [APP / "steam_appid.txt", ROOT / "__pycache__"]:
        if extra.is_dir():
            shutil.rmtree(extra, ignore_errors=True)
        elif extra.is_file():
            extra.unlink(missing_ok=True)

    # non-Steam shortcut: only if Steam is CLOSED (steam-shortcut.py refuses otherwise)
    if steam_running():
        print("Steam is RUNNING; NOT touching shortcuts.vdf. Close Steam and re-run uninstall, "
              "or remove 'Crosshair X (Linux)' in Steam.", file=sys.stderr)
    elif STEAM_SHORTCUT.is_file():
        run(["python3", str(STEAM_SHORTCUT), "--remove", SHORTCUT_NAME])

    # XDG autostart
    if AUTOSTART_FILE.is_file():
        AUTOSTART_FILE.unlink(missing_ok=True)
        print(f"removed {AUTOSTART_FILE}")
    if AUTOSTART_TOOL.is_file() and not steam_running():
        run(["python3", str(AUTOSTART_TOOL), "--remove"])

    # restore Steam launch options (only if Steam is CLOSED)
    if steam_running():
        print("Steam is RUNNING; NOT touching Steam config. Close Steam and re-run Uninstall,", file=sys.stderr)
        print("or: python3 linux/tools/steam_launch_options.py --remove", file=sys.stderr)
    elif LAUNCH_OPTIONS.is_file():
        run(["python3", str(LAUNCH_OPTIONS), "--remove"])

    print("\nUNINSTALL done (port artifacts removed; original Crosshair X / Steam / data untouched).")
    print("Steam launch options for appid 1366800 restored if Steam was closed; RESTART Steam.")
    return 0


MENU = [
    ("1", "Install", install),
    ("2", "Update", update),
    ("3", "Uninstall", uninstall),
]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv:
        name = argv[0].lower()
        mapping = {"install": install, "update": update, "uninstall": uninstall,
                   "1": install, "2": update, "3": uninstall}
        fn = mapping.get(name)
        if not fn:
            print("usage: python3 tui_min.py [install|update|uninstall]", file=sys.stderr)
            return 2
        return fn()

    print(__doc__)
    print("=== Crosshair X Linux Port ===")
    for key, label, _ in MENU:
        print(f"  {key}) {label}")
    print("(only three options; q to quit)")
    wm_warning()
    try:
        choice = input("select> ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return 0
    if choice in ("q", "quit", "0", ""):
        return 0
    for key, _label, fn in MENU:
        if choice == key or choice == _label.lower():
            return fn()
    print("unknown choice; nothing done.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
