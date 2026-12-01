#!/usr/bin/env python3
"""Terminal UI for the Crosshair X Linux port.

One place to do the things a user otherwise does by hand:

  * CONVERT  build the port from your own Steam copy of Crosshair X
  * UPDATE   re-build after Crosshair X (or this port) updates
  * STEAM    add / remove / inspect the port as a non-Steam game in Steam
  * plus launch, patch management, a doctor check, and the cursor adapter.

Dependency policy: Python 3 standard library only. The TUI itself needs
nothing extra. The things it drives have their own requirements, checked in
`doctor`: Node.js 18+ / npm (to build the app), python3 (patches/tools),
Go (optional, only for the cursor adapter), and your own purchased copy of
Crosshair X on Steam. It does NOT bundle, ship, or unlock Crosshair X; the
app is unpacked from app.asar in your Steam library and Steam licensing is
not bypassed. Steam must be CLOSED before adding/removing non-Steam shortcuts.

Two frontends share one backend:

  python3 tui.py                      interactive curses TUI (default)
  python3 tui.py --cli ...            plain output / scriptable (see --help)

Keys in the TUI: arrows/j/k move, Enter select, q/Esc back/quit;
left/right scroll inside output. The TUI itself opens no network; commands it
runs (git pull, npm install inside install.sh) may use the network as usual.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent          # port repo root
APP = ROOT / "app"
APP_ASAR_NAMES = ("app.asar",)
STEAM_APPID = "1366800"                          # real Crosshair X AppID
SHORTCUT_NAME = "Crosshair X (Linux)"
PATCHES = ROOT / "patches"
CURSOR_ADAPTER = ROOT / "linux" / "cursor-adapter"
STEAM_SHORTCUT = ROOT / "linux" / "tools" / "steam-shortcut.py"
INSTALL = ROOT / "install.sh"
RUN = ROOT / "run.sh"
STEAM_LAUNCH = ROOT / "steam-launch.sh"
PATCH_APPLY = PATCHES / "apply.py"
AUTOSTART_TOOL = ROOT / "linux" / "tools" / "autostart.py"

# --------------------------------------------------------------------------
# backend: run commands, never shell, capture output, honest status
# --------------------------------------------------------------------------


@dataclass
class Result:
    ok: bool
    title: str
    output: str
    code: int


def run_cmd(title: str, argv: list[str], cwd: Path | None = None,
            env_extra: dict[str, str] | None = None) -> Result:
    """Run a command without a shell. Capture stdout+stderr. No throwing."""
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    exe = shutil.which(argv[0]) if not Path(argv[0]).is_absolute() else argv[0]
    shown = " ".join(argv)
    if exe is None:
        return Result(False, title, f"$ {shown}\n[command not found: {argv[0]}]\n", 127)
    try:
        proc = subprocess.run(
            [exe, *argv[1:]],
            cwd=str(cwd or ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=3600,
        )
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "") + (exc.stderr or "")
        return Result(False, title, f"$ {shown}\n[timed out]\n{out}", 124)
    except OSError as exc:
        return Result(False, title, f"$ {shown}\n[error: {exc}]\n", 1)
    body = (proc.stdout or "") + (proc.stderr or "")
    return Result(proc.returncode == 0, title, f"$ {shown}\n{body}", proc.returncode)


def sh_output(argv: list[str]) -> str:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=10)
        return (p.stdout or "").strip()
    except Exception:
        return ""


def steam_running() -> bool:
    return bool(sh_output(["pgrep", "-x", "steam"]))


def which(name: str) -> str | None:
    return shutil.which(name)


def steam_roots() -> list[Path]:
    home = Path.home()
    roots = [home / ".local/share/Steam", home / ".steam/steam",
             home / ".steam/root/steamapps", home / ".steam/root"]
    return [r for r in roots if r.is_dir()]


def steam_libraries() -> list[Path]:
    libs: list[Path] = []
    for vdf in [Path.home() / ".steam/steam/libraryfolders.vdf",
                Path.home() / ".local/share/Steam/steamapps/libraryfolders.vdf"]:
        if vdf.is_file():
            try:
                text = vdf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for line in text.splitlines():
                line = line.strip()
                if line.startswith('"path"'):
                    parts = line.split('"')
                    if len(parts) >= 4:
                        p = Path(parts[3].replace("\\\\", "/"))
                        if p.is_dir():
                            libs.append(p)
    for r in steam_roots():
        libs.append(r)
    # de-dup, keep order
    seen: set[str] = set()
    out: list[Path] = []
    for p in libs:
        key = str(p.resolve())
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def find_app_asar() -> list[Path]:
    """Find Crosshair X app.asar in Steam libraries. No network."""
    hits: list[Path] = []
    roots: list[Path] = list(steam_roots())
    roots += [lib / "steamapps" for lib in steam_libraries()]
    for root in roots:
        base = root / "common" / "CrosshairX" / "resources"
        for name in APP_ASAR_NAMES:
            cand = base / name
            if cand.is_file():
                hits.append(cand)
    # de-dup
    seen: set[str] = set()
    out: list[Path] = []
    for h in hits:
        key = str(h.resolve())
        if key not in seen:
            seen.add(key)
            out.append(h)
    return out


# --------------------------------------------------------------------------
# actions (shared by TUI and CLI). Each returns a Result; nothing silent.
# --------------------------------------------------------------------------


def act_convert(asar: str | None = None) -> Result:
    """Run install.sh: build app/ from your own Steam copy."""
    if asar:
        if not Path(asar).is_file():
            return Result(False, "Convert", f"file not found: {asar}\n", 1)
        argv = ["bash", str(INSTALL), asar]
    else:
        found = find_app_asar()
        note = ""
        if found:
            note = "auto-discovered app.asar:\n" + "\n".join(f"  {p}" for p in found) + "\n\n"
            # forward the discovered app.asar explicitly; do not rely on
            # install.sh's own (more limited) discovery.
            argv = ["bash", str(INSTALL), str(found[0])]
        else:
            argv = ["bash", str(INSTALL)]  # let install.sh try its own discovery
        res = run_cmd("Convert (install.sh)", argv)
        res.output = note + res.output
        return res
    return run_cmd("Convert (install.sh)", argv)


def act_update_port() -> Result:
    """Update this port itself (git pull --ff-only). Local edits block it honestly."""
    if not (ROOT / ".git").is_dir():
        return Result(False, "Update port", "not a git checkout; nothing to pull\n", 1)
    if not which("git"):
        return Result(False, "Update port", "git not found\n", 127)
    return run_cmd("Update port (git pull --ff-only)",
                   ["git", "pull", "--ff-only"], cwd=ROOT)


def act_update_app(asar: str | None = None) -> Result:
    """Re-build app/ from Steam after Crosshair X updates, then re-check patches.

    install.sh removes app/out, app/config, app/community-backup, re-unpacks,
    rewrites app/package.json, re-installs npm deps, re-applies patches, and
    re-extracts the tray icon. It never touches Steam. applied-patch state in
    patches/ is reset because output is re-unpacked fresh.
    """
    conv = act_convert(asar)
    out = conv.output
    ok = conv.ok
    # Post-check patch drift against the freshly unpacked bundle (read-only).
    if ok and (APP / "out/main/index.js").is_file():
        chk = run_cmd("Patch check", ["python3", str(PATCH_APPLY), "--check"])
        out += "\n----- patch check after rebuild -----\n" + chk.output
        ok = ok and chk.ok
    return Result(ok, "Update app", out, conv.code)


def act_patches(mode: str) -> Result:
    """mode: check | apply | revert."""
    if not (APP / "out/main/index.js").is_file():
        return Result(False, "Patches",
                      "app/out/main/index.js not found; convert first (install.sh)\n", 1)
    if mode == "check":
        return run_cmd("Patches: check", ["python3", str(PATCH_APPLY), "--check"])
    if mode == "apply":
        return run_cmd("Patches: apply", ["python3", str(PATCH_APPLY)])
    if mode == "revert":
        return run_cmd("Patches: revert", ["python3", str(PATCH_APPLY), "--revert"])
    return Result(False, "Patches", f"unknown mode {mode}\n", 1)


def act_add_steam() -> Result:
    """Add the port as a non-Steam game. Steam MUST be closed."""
    if steam_running():
        return Result(False, "Add non-Steam game",
                      "Steam is running. Close Steam completely and retry;\n"
                      "Steam rewrites shortcuts.vdf on exit and would lose the edit.\n", 1)
    if not STEAM_LAUNCH.is_file():
        return Result(False, "Add non-Steam game", f"missing {STEAM_LAUNCH}\n", 1)
    if not os.access(STEAM_LAUNCH, os.X_OK):
        os.chmod(STEAM_LAUNCH, 0o755)
    if not (APP / "node_modules/.bin/electron").exists():
        return Result(False, "Add non-Steam game",
                      "app is not built yet; run Convert first so app/node_modules/electron exists.\n"
                      "Otherwise the Steam shortcut would point at a non-working launcher.\n", 1)
    res = run_cmd("Add non-Steam game",
                  ["python3", str(STEAM_SHORTCUT), "--add"])
    res.output += (
        "\nAfter this, start Steam:\n"
        f"  - a shortcut '{SHORTCUT_NAME}' appears in your library;\n"
        f"  - it runs steam-launch.sh with SteamAppId/SteamGameId={STEAM_APPID};\n"
        "  - you can hide (not delete) the original Windows Crosshair X entry;\n"
        "  - recommended compositor config: see compositor/ (e.g. Hyprland).\n"
        "Note: Steamworks itself is NOT implemented in this port; SteamAppId only\n"
        "stops Crosshair X from thinking Steam is absent.\n"
    )
    return res


def act_remove_steam() -> Result:
    if steam_running():
        return Result(False, "Remove non-Steam game",
                      "Steam is running. Close Steam completely and retry.\n", 1)
    return run_cmd("Remove non-Steam game",
                   ["python3", str(STEAM_SHORTCUT), "--remove", SHORTCUT_NAME])


def act_steam_show() -> Result:
    return run_cmd("Existing non-Steam shortcuts",
                   ["python3", str(STEAM_SHORTCUT), "--show"])


def act_launch(from_steam: bool = False) -> Result:
    """Launch the port detached (GUI app); does not block the TUI. No hidden work."""
    script = STEAM_LAUNCH if from_steam else RUN
    title = "Launch" + (" (Steam)" if from_steam else "")
    if not script.is_file():
        return Result(False, title, f"missing {script}\n", 1)
    built = APP / "node_modules/.bin/electron"
    note = "" if built.exists() else "note: app not built yet; run Convert first.\n"
    try:
        proc = subprocess.Popen(
            ["bash", str(script)],
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        return Result(False, title, note + f"failed to launch: {exc}\n", 1)
    return Result(True, title,
                  note + f"launched {script.name} (pid {proc.pid}); "
                         f"output goes to the app, diagnostics in "
                         f"$XDG_RUNTIME_DIR/crosshair-x-diag/\n", 0)


def act_autostart(mode: str) -> Result:
    if not AUTOSTART_TOOL.is_file():
        return Result(False, "Autostart", f"missing {AUTOSTART_TOOL}\n", 1)
    flag = {"install": "--install", "remove": "--remove", "show": "--show",
            "dry-run": "--dry-run"}.get(mode, "--show")
    return run_cmd(f"Autostart: {mode}", ["python3", str(AUTOSTART_TOOL), flag])


def act_cursor_build() -> Result:
    if not which("go"):
        return Result(False, "Cursor adapter", "Go toolchain not found (optional).\n", 127)
    out_bin = Path.home() / ".local/bin/crosshairx-cursor-adapter"
    out_bin.parent.mkdir(parents=True, exist_ok=True)
    return run_cmd("Cursor adapter: go build",
                   ["go", "build", "-o", str(out_bin), "."], cwd=CURSOR_ADAPTER)


def doctor() -> str:
    """Read-only health check. Honest 'unknown' when something can't be checked."""
    lines: list[str] = []
    ok = "OK  "
    no = "MISS"
    unk = "????"

    def line(tag: str, msg: str) -> None:
        lines.append(f"[{tag}] {msg}")

    # toolchains
    for tool, why in [("python3", "patches/tools"), ("node", "app runtime"),
                      ("npm", "install app deps"), ("git", "update port"),
                      ("go", "cursor adapter (optional)"),
                      ("systemctl", "cursor adapter service (optional)")]:
        p = which(tool)
        line(ok if p else no, f"{tool}: {p or 'not found'}   ({why})")

    # python version
    pv = sh_output(["python3", "--version"]) or "unknown"
    nv = sh_output(["node", "--version"]) or "unknown"
    line(unk if nv == "unknown" else ok, f"python {pv}, node {nv} (need Node 18+)")

    # port files
    for f in [INSTALL, RUN, STEAM_LAUNCH, PATCH_APPLY, STEAM_SHORTCUT,
              ROOT / "patches/patches.json", ROOT / "LICENSE", ROOT / "NOTICE.md"]:
        line(ok if f.is_file() else no, f"file: {f.relative_to(ROOT)}")
    if STEAM_LAUNCH.is_file():
        line(ok if os.access(STEAM_LAUNCH, os.X_OK) else no,
             f"executable: {STEAM_LAUNCH.name}")

    # app.asar (your own Steam copy)
    found = find_app_asar()
    if found:
        for p in found:
            line(ok, f"Crosshair X app.asar (Steam): {p}")
    else:
        line(no, "Crosshair X app.asar not found in Steam libraries "
                 "(need your own purchased Crosshair X installed)")

    # built app
    bundle = APP / "out/main/index.js"
    electron = APP / "node_modules/.bin/electron"
    logo = APP / "resources/logo.png"
    line(ok if bundle.is_file() else no, f"built bundle: {bundle.relative_to(ROOT)}")
    line(ok if electron.exists() else no, f"electron installed: {electron.relative_to(ROOT)}")
    line(ok if logo.is_file() else no, f"tray icon: {logo.relative_to(ROOT)} (from install.sh)")

    # patch drift (read-only; only if built)
    if bundle.is_file():
        chk = run_cmd("patch-check", ["python3", str(PATCH_APPLY), "--check"])
        first = "\n".join(chk.output.splitlines()[:3])
        line(ok if chk.ok else no, "patch drift check (apply.py --check): "
             + ("clean" if chk.ok else "DRIFT/MISSING - see 'Patches'. output head: " + first))
    else:
        line(unk, "patch drift check: skipped (app not built)")

    # Steam
    line(ok if not steam_running() else no,
         "Steam closed (required for shortcut edits): "
         + ("closed" if not steam_running() else "RUNNING"))
    steam_root = Path.home() / ".local/share/Steam"
    line(ok if steam_root.is_dir() else no, f"Steam root: {steam_root}")
    show = act_steam_show()
    exact = SHORTCUT_NAME in show.output
    any_cx = "Crosshair X" in show.output
    if exact:
        label = f"non-Steam shortcut '{SHORTCUT_NAME}': present"
    elif any_cx:
        label = f"non-Steam Crosshair X shortcut present (not '{SHORTCUT_NAME}'; 'add' would add a separate one)"
    else:
        label = f"non-Steam shortcut '{SHORTCUT_NAME}': not confirmed"
    line(ok if (exact or any_cx) else unk, label)

    # XDG autostart
    autostart_file = (Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
                      / "autostart" / "crosshair-x.desktop")
    line(ok if autostart_file.is_file() else unk,
         f"XDG autostart: {'enabled' if autostart_file.is_file() else 'not enabled'} ({autostart_file})")

    # compositor hint
    xdg = os.environ.get("XDG_CURRENT_DESKTOP", "") + " " + os.environ.get("XDG_SESSION_TYPE", "")
    line(unk, f"session: {xdg.strip() or 'unknown'}; overlay needs compositor rule, see compositor/")

    return "\n".join(lines)


# --------------------------------------------------------------------------
# plain CLI frontend
# --------------------------------------------------------------------------


def print_result(res: Result) -> int:
    sys.stdout.write(res.output)
    if not res.output.endswith("\n"):
        sys.stdout.write("\n")
    print(f"[{res.title}] -> {'OK' if res.ok else 'FAILED'} (exit {res.code})")
    return 0 if res.ok else 1


def run_cli(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="tui.py",
        description="Crosshair X Linux port - TUI / CLI.")
    ap.add_argument("--cli", action="store_true", help="scriptable output mode")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("convert", help="build app/ from your own Steam copy (install.sh)")
    p.add_argument("--asar", help="explicit path to app.asar")
    sub.add_parser("update", help="update port (git pull) + rebuild app + patch check")
    p = sub.add_parser("update-app", help="rebuild app/ after Crosshair X update")
    p.add_argument("--asar", help="explicit path to app.asar")
    sub.add_parser("update-port", help="git pull --ff-only this port")
    p = sub.add_parser("patches", help="patch management")
    p.add_argument("mode", choices=["check", "apply", "revert"])
    sub.add_parser("add-steam", help="add port as non-Steam game (Steam closed)")
    sub.add_parser("remove-steam", help="remove non-Steam shortcut (Steam closed)")
    sub.add_parser("steam-show", help="list non-Steam shortcuts")
    p = sub.add_parser("launch", help="launch the port")
    p.add_argument("--from-steam", action="store_true", help="use steam-launch.sh")
    sub.add_parser("cursor-build", help="build cursor adapter (Go)")
    p = sub.add_parser("autostart", help="XDG autostart at login")
    p.add_argument("mode", choices=["install", "remove", "show", "dry-run"], default="show", nargs="?")
    sub.add_parser("doctor", help="read-only health check")

    args = ap.parse_args(argv)
    cmd = args.cmd

    if cmd is None:
        return run_fallback_menu() if args.cli else run_tui_entry()
    if cmd == "convert":
        return print_result(act_convert(args.asar))
    if cmd == "update":
        r1 = act_update_port()
        print_result(r1)
        r2 = act_update_app(None)
        return print_result(r2)
    if cmd == "update-app":
        return print_result(act_update_app(args.asar))
    if cmd == "update-port":
        return print_result(act_update_port())
    if cmd == "patches":
        return print_result(act_patches(args.mode))
    if cmd == "add-steam":
        return print_result(act_add_steam())
    if cmd == "remove-steam":
        return print_result(act_remove_steam())
    if cmd == "steam-show":
        return print_result(act_steam_show())
    if cmd == "launch":
        return print_result(act_launch(args.from_steam))
    if cmd == "cursor-build":
        return print_result(act_cursor_build())
    if cmd == "autostart":
        return print_result(act_autostart(args.mode))
    if cmd == "doctor":
        print(doctor())
        return 0
    return 2


# --------------------------------------------------------------------------
# curses TUI frontend
# --------------------------------------------------------------------------


def run_tui_entry() -> int:
    try:
        import curses
    except Exception:
        return run_fallback_menu()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return run_fallback_menu()
    try:
        return curses.wrapper(_tui_main)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # never leave the terminal in a broken state
        try:
            curses.endwin()
        except Exception:
            pass
        print(f"TUI error: {exc}", file=sys.stderr)
        return run_fallback_menu()


def run_fallback_menu() -> int:
    """Plain numbered menu when curses/tty isn't available. Same actions."""
    print(__doc__)
    while True:
        print("\n=== Crosshair X Linux Port ===")
        print(" 1 Convert (build from your Steam copy)")
        print(" 2 Update (port + app + patch check)")
        print(" 3 Add non-Steam game (Steam closed)")
        print(" 4 Remove non-Steam game (Steam closed)")
        print(" 5 Show non-Steam shortcuts")
        print(" 6 Doctor (health check)")
        print(" 7 Launch")
        print(" 8 Patches check")
        print(" 0 Quit")
        try:
            choice = input("select> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            return 0
        if choice == "1":
            print_result(act_convert(None))
        elif choice == "2":
            print_result(act_update_port())
            print_result(act_update_app(None))
        elif choice == "3":
            print_result(act_add_steam())
        elif choice == "4":
            print_result(act_remove_steam())
        elif choice == "5":
            print_result(act_steam_show())
        elif choice == "6":
            print(doctor())
        elif choice == "7":
            print_result(act_launch(False))
        elif choice == "8":
            print_result(act_patches("check"))


# --------------------------------------------------------------------------
# curses TUI frontend: centered text, categorized menu, progress bars
# --------------------------------------------------------------------------

import queue
import threading
import time


# --------------------------------------------------------------------------
# curses TUI frontend: modern look (rounded panels, spinner, smooth progress,
# key-hint footer), centered text, categorized menu. Stdlib only.
# --------------------------------------------------------------------------

import locale
import queue
import threading
import time

# design language inspired by Charm Bubble Tea/Lip Gloss + Textual, reimplemented
# in raw curses. no new dependency.
SPINNER = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⦠", "⦦", "⦧", "⦇", "⦏"]
# Rounded box (Lip Gloss 'RoundedBorder'); ASCII fallback if unicode unsupported.
BOX = {"tl": "╭", "tr": "╮", "bl": "╰", "br": "╯", "h": "─", "v": "│"}
BOX_ASCII = {"tl": "+", "tr": "+", "bl": "+", "br": "+", "h": "-", "v": "|"}
BAR_FULL = "━"
BAR_HEAD = "╸"
BAR_EMPTY = "─"
SCROLL = "█"

# color pair ids
C_BORDER = 1
C_TITLE = 2
C_OK = 3
C_ERR = 4
C_WARN = 5
C_HINT = 6
C_SEL = 7
C_ACCENT = 8
C_DIM = 9
C_MODAL = 10
C_SHADE = 11

_UNICODE = True


def _glyph(u: str, a: str) -> str:
    return u if _UNICODE else a


def _addnstr(stdscr, y, x, s, n, attr=0) -> None:
    try:
        stdscr.addnstr(y, x, s, max(0, n), attr)
    except Exception:
        pass


def _addcstr(stdscr, y, s, w, attr=0, x_min=0) -> None:
    s = s if len(s) <= max(0, w - 1 - x_min) else s[: max(0, w - 1 - x_min)]
    x = x_min + max(0, (w - x_min - len(s)) // 2)
    _addnstr(stdscr, y, x, s, w - x, attr)


def _pair(n: int) -> int:
    import curses
    try:
        return curses.color_pair(n)
    except Exception:
        return 0


def _box(stdscr, y, x, h, w, title=None, color=0, title_color=0) -> None:
    """Rounded bordered panel; optional centered title embedded in top border."""
    if h < 2 or w < 2:
        return
    b = BOX if _UNICODE else BOX_ASCII
    h_line = b["h"]
    # top
    _addnstr(stdscr, y, x, b["tl"] + h_line * (w - 2) + b["tr"], w, color)
    # bottom
    _addnstr(stdscr, y + h - 1, x, b["bl"] + h_line * (w - 2) + b["br"], w, color)
    # sides
    for i in range(1, h - 1):
        _addnstr(stdscr, y + i, x, b["v"], 1, color)
        _addnstr(stdscr, y + i, x + w - 1, b["v"], 1, color)
    if title:
        t = f" {title} "
        t = t if len(t) <= w - 4 else t[: max(0, w - 4)]
        tx = x + max(2, (w - len(t)) // 2)
        _addnstr(stdscr, y, tx, t, max(0, x + w - tx), title_color or color)


def _spinner(elapsed: float) -> str:
    return SPINNER[int(elapsed * 10) % len(SPINNER)] if _UNICODE else "|/-\\"[int(elapsed * 10) % 4]


def _progress_bar(stdscr, y, w, fraction, label, elapsed) -> None:
    """Centered smooth bar. fraction None => indeterminate sweeping + spinner."""
    bar_w = max(8, min(w - 8, 56))
    x = max(1, (w - bar_w - 6) // 2)
    full, head, empty = (BAR_FULL, BAR_HEAD, BAR_EMPTY) if _UNICODE else ("=", ">", "-")
    if fraction is None:
        spin = _spinner(elapsed)
        span = max(1, bar_w - 6)
        pos = int(elapsed * 14) % (span + 6)
        start = max(0, min(span, pos - 3))
        cells = [head if i == start else (full if start < i < start + 3 else empty)
                 for i in range(bar_w)]
        # leading partial + trailing
        bar = "".join(cells)
        pct = "    "
        _addnstr(stdscr, y, x, spin + " ", 2, _pair(C_ACCENT))
        _addnstr(stdscr, y, x + 2, bar, bar_w, _pair(C_ACCENT))
        _addnstr(stdscr, y, x + 2 + bar_w + 1, "...", 3, _pair(C_DIM))
    else:
        frac = max(0.0, min(1.0, fraction))
        fill = int(frac * bar_w)
        # smooth half cell
        bar = full * fill + (head if (fill < bar_w and frac * bar_w - fill >= 0.5) else "") \
            + empty * max(0, bar_w - fill - (1 if (fill < bar_w and frac * bar_w - fill >= 0.5) else 0))
        bar = bar[:bar_w].ljust(bar_w, empty)
        pct = f"{int(frac * 100):3d}%"
        _addnstr(stdscr, y, x, bar, bar_w, _pair(C_OK if frac >= 1.0 else C_ACCENT))
        _addnstr(stdscr, y, x + bar_w + 1, pct, 4, _pair(C_TITLE))
    if label:
        _addcstr(stdscr, y + 1, label, w, _pair(C_DIM))


def run_op(stdscr, title, argv, total=None, cwd=None, env_extra=None,
           stage_marker=None, count_pred=None, cancelable=True) -> Result:
    """Run command streaming output; draw a live panel + progress bar.

    Determinate when `total` known (counts REAL emitted lines); indeterminate
    sweeping + spinner otherwise; no fake progress; elapsed + live tail;
    q/Esc cancels (terminate child, honest '[cancelled]'); then scrollable
    result. stdlib only.
    """
    import curses

    exe = shutil.which(argv[0]) if not Path(argv[0]).is_absolute() else argv[0]
    shown = " ".join(argv)
    if exe is None:
        return Result(False, title, f"$ {shown}\n[command not found: {argv[0]}]\n", 127)
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    try:
        proc = subprocess.Popen([exe, *argv[1:]], cwd=str(cwd or ROOT), env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, text=True, bufsize=1)
    except OSError as exc:
        return Result(False, title, f"$ {shown}\n[error: {exc}]\n", 1)

    lines: list[str] = []
    q: "queue.Queue[str]" = queue.Queue()
    reader_done = {"v": False}

    def reader() -> None:
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                q.put(line.rstrip("\n"))
        except Exception:
            pass
        finally:
            reader_done["v"] = True

    th = threading.Thread(target=reader, daemon=True)
    th.start()

    stdscr.timeout(100)
    started = time.monotonic()
    cancelled = False
    done = 0
    label = "starting"

    while True:
        while True:
            try:
                line = q.get_nowait()
            except queue.Empty:
                break
            lines.append(line)
            if stage_marker and line.startswith(stage_marker):
                label = line[len(stage_marker):].strip() or label
                done += 1
            elif count_pred and count_pred(line):
                done += 1
            if line.strip():
                label = line.strip()[: max(8, stdscr.getmaxyx()[1] - 8)]
        ret = proc.poll()
        finished = ret is not None and reader_done["v"] and q.empty()
        elapsed = time.monotonic() - started

        stdscr.erase()
        h, w = stdscr.getmaxyx()
        # header bar
        _addnstr(stdscr, 0, 0, " " * (w - 1), w - 1, _pair(C_TITLE))
        _addcstr(stdscr, 0, title, w, _pair(C_TITLE))
        # bordered panel
        px, py, pw, ph = 1, 2, max(4, w - 2), max(4, h - 3)
        _box(stdscr, py, px, ph, pw, title="running" if not finished else "done",
             color=_pair(C_BORDER), title_color=_pair(C_ACCENT))
        _addcstr(stdscr, py + 1, shown, pw - 2, _pair(C_DIM), x_min=px + 1)
        fraction = None
        if total and total > 0:
            fraction = min(1.0, done / total)
            if finished and ret == 0:
                fraction = 1.0
        _progress_bar(stdscr, py + 3, pw - 2 + px, fraction, label, elapsed)
        info = f"elapsed {int(elapsed)}s   lines {len(lines)}"
        if total and total > 0:
            info += f"   {done}/{total}"
        _addcstr(stdscr, py + 5, info, pw - 2, _pair(C_DIM), x_min=px + 1)
        # inner output tail
        inner_top = py + 7
        inner_h = max(1, py + ph - inner_top - 1)
        tail = lines[-inner_h:]
        for i, ln in enumerate(tail):
            yy = inner_top + i
            if yy >= py + ph - 1:
                break
            _addcstr(stdscr, yy, ln, pw - 2, 0, x_min=px + 1)
        # footer
        hint = " q/Esc cancel " if cancelable else " please wait "
        _addnstr(stdscr, h - 1, 0, " " * (w - 1), w - 1, _pair(C_HINT))
        _addcstr(stdscr, h - 1, hint, w, _pair(C_HINT))
        stdscr.refresh()

        key = stdscr.getch()
        if key in (ord("q"), 27) and cancelable and not finished:
            cancelled = True
            try:
                proc.terminate()
            except Exception:
                pass
        if finished:
            break

    proc.wait()
    th.join(timeout=1)
    while not q.empty():
        lines.append(q.get_nowait())
    stdscr.timeout(-1)

    ok = (proc.returncode == 0) and not cancelled
    out = f"$ {shown}\n" + "\n".join(lines)
    if cancelled:
        out += "\n[cancelled by user]"
    _screen(stdscr, title + (" [OK]" if ok else " [FAILED]"), out,
            _pair(C_OK) if ok else _pair(C_ERR))
    return Result(ok, title, out, 130 if cancelled else proc.returncode)


def _screen(stdscr, title: str, body: str, color: int = 0) -> None:
    """Bordered scrollable output panel; centered; h-scroll; scrollbar."""
    import curses
    lines = body.splitlines() or ["(no output)"]
    top = 0
    left = 0
    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        _addnstr(stdscr, 0, 0, " " * (w - 1), w - 1, _pair(C_TITLE))
        _addcstr(stdscr, 0, title, w, _pair(C_TITLE))
        px, py, pw, ph = 1, 2, max(4, w - 2), max(4, h - 3)
        _box(stdscr, py, px, ph, pw, color=_pair(C_BORDER), title_color=_pair(C_ACCENT))
        view_h = max(1, ph - 2)
        for i in range(view_h):
            li = top + i
            if li >= len(lines):
                break
            _addcstr(stdscr, py + 1 + i, lines[li][left:], pw - 3, color, x_min=px + 1)
        # scrollbar (inside right border)
        if len(lines) > view_h:
            track = view_h
            thumb = max(1, int(track * view_h / len(lines)))
            pos = int(track * top / max(1, len(lines) - view_h))
            for i in range(track):
                ch = SCROLL if pos <= i < pos + thumb else _glyph("│", "|")
                _addnstr(stdscr, py + 1 + i, px + pw - 2, ch, 1, _pair(C_DIM))
        hint = "↑/↓ scroll · ←/→ h-scroll · PgUp/PgDn · q/Esc back"
        _addnstr(stdscr, h - 1, 0, " " * (w - 1), w - 1, _pair(C_HINT))
        _addcstr(stdscr, h - 1, hint, w, _pair(C_HINT))
        pos_s = f"{top + 1}-{min(top + view_h, len(lines))}/{len(lines)}"
        _addnstr(stdscr, h - 1, max(1, w - len(pos_s) - 2), pos_s, len(pos_s), _pair(C_HINT))
        stdscr.refresh()
        key = stdscr.getch()
        if key in (ord("q"), 27):
            return
        if key in (curses.KEY_UP, ord("k")):
            top = max(0, top - 1)
        elif key in (curses.KEY_DOWN, ord("j")):
            top = min(max(0, len(lines) - view_h), top + 1)
        elif key == curses.KEY_PPAGE:
            top = max(0, top - view_h)
        elif key == curses.KEY_NPAGE:
            top = min(max(0, len(lines) - view_h), top + view_h)
        elif key in (curses.KEY_LEFT, ord("h")):
            left = max(0, left - 4)
        elif key in (curses.KEY_RIGHT, ord("l")):
            left += 4


def _confirm(stdscr, question: str) -> bool:
    """Centered rounded modal confirm with opaque backdrop + solid panel.

    Not transparent: a fullscreen dimmed backdrop clears underlying text and
    the modal interior is filled with a solid background color, so the prompt
    stays readable over anything beneath.
    """
    import curses
    h, w = stdscr.getmaxyx()
    q = question if len(question) <= w - 12 else question[: max(1, w - 13)]
    bw = max(len(q) + 8, 24)
    bh = 5
    x = max(0, (w - bw) // 2)
    y = max(0, (h - bh) // 2)
    # 1) fullscreen dimmed backdrop (not transparent; clears what is under it)
    stdscr.erase()
    shade = " " * max(0, w - 1)
    for r in range(max(0, h - 1)):
        _addnstr(stdscr, r, 0, shade, w - 1, _pair(C_SHADE))
    # 2) bordered modal
    _box(stdscr, y, x, bh, bw, title="confirm", color=_pair(C_MODAL), title_color=_pair(C_WARN))
    # 3) solid opaque interior fill (so nothing shows through)
    for r in range(y + 1, y + bh - 1):
        _addnstr(stdscr, r, x + 1, " " * (bw - 2), bw - 2, _pair(C_MODAL))
    _addcstr(stdscr, y + 1, q, bw - 2, _pair(C_MODAL), x_min=x + 1)
    _addcstr(stdscr, y + 3, "(y)es   (n)o / Enter=no", bw - 2, _pair(C_WARN) | curses.A_BOLD, x_min=x + 1)
    stdscr.refresh()
    key = stdscr.getch()
    return key in (ord("y"), ord("Y"))


def _show_result(stdscr, res: Result) -> None:
    status = "OK" if res.ok else "FAILED"
    _screen(stdscr, f"{res.title} [{status} exit={res.code}]", res.output,
            _pair(C_OK) if res.ok else _pair(C_ERR))


def _n_patches() -> int:
    try:
        import json
        data = json.loads((PATCHES / "patches.json").read_text(encoding="utf-8"))
        return len(data.get("patches", []))
    except Exception:
        return 0


def _convert_argv(asar: str | None = None) -> tuple[list[str], str]:
    if asar:
        return (["bash", str(INSTALL), asar], f"app.asar: {asar}\n")
    found = find_app_asar()
    note = ""
    if found:
        note = "auto-discovered app.asar: " + str(found[0]) + "\n"
        return (["bash", str(INSTALL), str(found[0])], note)
    return (["bash", str(INSTALL)], note)


def _t_convert(stdscr) -> None:
    argv, note = _convert_argv(None)
    run_op(stdscr, "Convert (install.sh)" + ("  " + note.strip() if note.strip() else ""),
           argv, total=8, stage_marker="== ")


def _t_update(stdscr) -> None:
    if not _confirm(stdscr, "Update port (git pull) + rebuild app + patch check?"):
        return
    out_parts: list[str] = []
    ok_all = True
    if (ROOT / ".git").is_dir() and which("git"):
        r1 = run_op(stdscr, "Update port (git pull --ff-only)",
                    ["git", "pull", "--ff-only"], cwd=ROOT, cancelable=False)
        out_parts.append("===== port update =====\n" + r1.output)
        ok_all = ok_all and r1.ok
    argv, note = _convert_argv(None)
    r2 = run_op(stdscr, "Rebuild app (install.sh)", argv, total=8, stage_marker="== ")
    out_parts.append("===== app rebuild =====\n" + note + r2.output)
    ok_all = ok_all and r2.ok
    if ok_all and (APP / "out/main/index.js").is_file():
        r3 = run_op(stdscr, "Patch check", ["python3", str(PATCH_APPLY), "--check"],
                    total=_n_patches(), count_pred=lambda ln: ln.strip().startswith("["),
                    cancelable=False)
        out_parts.append("===== patch check =====\n" + r3.output)
        ok_all = ok_all and r3.ok
    _screen(stdscr, "Update [OK]" if ok_all else "Update [FAILED]", "\n".join(out_parts))


def _t_update_app(stdscr) -> None:
    if not _confirm(stdscr, "Rebuild app/ from Steam (re-unpack + patch)?"):
        return
    argv, note = _convert_argv(None)
    run_op(stdscr, "Update app (install.sh)", argv, total=8, stage_marker="== ")


def _t_update_port(stdscr) -> None:
    if not (ROOT / ".git").is_dir():
        _screen(stdscr, "Update port", "not a git checkout; nothing to pull\n")
        return
    run_op(stdscr, "Update port (git pull --ff-only)",
           ["git", "pull", "--ff-only"], cwd=ROOT, cancelable=False)


def _t_add_steam(stdscr) -> None:
    if steam_running():
        _screen(stdscr, "Add non-Steam game",
                "Steam is RUNNING.\n\nClose Steam completely, then try again.\n"
                "Steam rewrites shortcuts.vdf on exit and would lose the edit.\n", _pair(C_ERR))
        return
    if not (APP / "node_modules/.bin/electron").exists():
        _screen(stdscr, "Add non-Steam game",
                "app is not built yet; run Convert first so app/node_modules/electron exists.\n"
                "Otherwise the Steam shortcut would point at a non-working launcher.\n", _pair(C_ERR))
        return
    if not _confirm(stdscr, "Add non-Steam game 'Crosshair X (Linux)'? (Steam closed)"):
        return
    if not os.access(STEAM_LAUNCH, os.X_OK):
        try:
            os.chmod(STEAM_LAUNCH, 0o755)
        except OSError:
            pass
    run_op(stdscr, "Add non-Steam game",
           ["python3", str(STEAM_SHORTCUT), "--add"], cancelable=False)


def _t_remove_steam(stdscr) -> None:
    if steam_running():
        _screen(stdscr, "Remove non-Steam game",
                "Steam is RUNNING. Close Steam completely, then try again.\n", _pair(C_ERR))
        return
    if not _confirm(stdscr, f"Remove non-Steam shortcut '{SHORTCUT_NAME}'?"):
        return
    run_op(stdscr, "Remove non-Steam game",
           ["python3", str(STEAM_SHORTCUT), "--remove", SHORTCUT_NAME], cancelable=False)


def _t_steam_show(stdscr) -> None:
    run_op(stdscr, "Existing non-Steam shortcuts",
           ["python3", str(STEAM_SHORTCUT), "--show"], cancelable=False)


def _t_patch_check(stdscr) -> None:
    if not (APP / "out/main/index.js").is_file():
        _screen(stdscr, "Patches", "app not built; convert first\n")
        return
    run_op(stdscr, "Patches: check", ["python3", str(PATCH_APPLY), "--check"],
           total=_n_patches(), count_pred=lambda ln: ln.strip().startswith("["), cancelable=False)


def _t_patch_apply(stdscr) -> None:
    if not (APP / "out/main/index.js").is_file():
        _screen(stdscr, "Patches", "app not built; convert first\n")
        return
    if not _confirm(stdscr, "Apply bundle patches? (apply.py keeps backup; 'check' first is safer)"):
        return
    run_op(stdscr, "Patches: apply", ["python3", str(PATCH_APPLY)],
           total=_n_patches(), count_pred=lambda ln: ln.strip().startswith("["), cancelable=False)


def _t_patch_revert(stdscr) -> None:
    if not (APP / "out/main/index.js").is_file():
        _screen(stdscr, "Patches", "app not built; convert first\n")
        return
    if not _confirm(stdscr, "Revert all applied bundle patches?"):
        return
    run_op(stdscr, "Patches: revert", ["python3", str(PATCH_APPLY), "--revert"],
           total=_n_patches(), count_pred=lambda ln: ln.strip().startswith("["), cancelable=False)


def _t_launch(stdscr) -> None:
    _show_result(stdscr, act_launch(False))


def _t_launch_steam(stdscr) -> None:
    _show_result(stdscr, act_launch(True))


def _t_cursor_build(stdscr) -> None:
    if not which("go"):
        _screen(stdscr, "Cursor adapter", "Go toolchain not found (optional).\n")
        return
    out_bin = Path.home() / ".local/bin/crosshairx-cursor-adapter"
    out_bin.parent.mkdir(parents=True, exist_ok=True)
    run_op(stdscr, "Cursor adapter: go build",
           ["go", "build", "-o", str(out_bin), "."], cwd=CURSOR_ADAPTER, cancelable=False)


def _t_autostart_install(stdscr) -> None:
    if not _confirm(stdscr, "Enable XDG autostart at login (write ~/.config/autostart)?"):
        return
    run_op(stdscr, "Autostart: install",
           ["python3", str(AUTOSTART_TOOL), "--install"], cancelable=False)


def _t_autostart_remove(stdscr) -> None:
    if not _confirm(stdscr, "Remove XDG autostart entry?"):
        return
    run_op(stdscr, "Autostart: remove",
           ["python3", str(AUTOSTART_TOOL), "--remove"], cancelable=False)


def _t_autostart_show(stdscr) -> None:
    run_op(stdscr, "Autostart: show",
           ["python3", str(AUTOSTART_TOOL), "--show"], cancelable=False)


def _t_doctor(stdscr) -> None:
    _screen(stdscr, "Doctor", doctor())


def _tui_main(stdscr) -> int:
    import curses

    # UTF-8 locale for unicode box-drawing/spinner; fall back to ASCII glyphs.
    global _UNICODE
    try:
        locale.setlocale(locale.LC_ALL, "")
    except Exception:
        pass
    enc = (sys.stdout.encoding or "").lower()
    _UNICODE = ("utf" in enc) or enc in ("utf-8", "utf8", "")

    curses.curs_set(0)
    stdscr.keypad(True)
    try:
        curses.start_color()
        curses.use_default_colors()
        if curses.COLORS >= 256:
            curses.init_pair(C_BORDER, 240, -1)
            curses.init_pair(C_TITLE, 15, 24)
            curses.init_pair(C_OK, 114, -1)
            curses.init_pair(C_ERR, 203, -1)
            curses.init_pair(C_WARN, 214, -1)
            curses.init_pair(C_HINT, 250, 236)
            curses.init_pair(C_SEL, 16, 39)
            curses.init_pair(C_ACCENT, 39, -1)
            curses.init_pair(C_DIM, 245, -1)
            curses.init_pair(C_MODAL, 231, 236)   # solid opaque modal bg
            curses.init_pair(C_SHADE, 245, 235)   # dimmed fullscreen backdrop
        else:
            curses.init_pair(C_BORDER, curses.COLOR_WHITE, -1)
            curses.init_pair(C_TITLE, curses.COLOR_WHITE, curses.COLOR_BLUE)
            curses.init_pair(C_OK, curses.COLOR_GREEN, -1)
            curses.init_pair(C_ERR, curses.COLOR_RED, -1)
            curses.init_pair(C_WARN, curses.COLOR_YELLOW, -1)
            curses.init_pair(C_HINT, curses.COLOR_WHITE, curses.COLOR_BLACK)
            curses.init_pair(C_SEL, curses.COLOR_BLACK, curses.COLOR_CYAN)
            curses.init_pair(C_ACCENT, curses.COLOR_CYAN, -1)
            curses.init_pair(C_DIM, curses.COLOR_WHITE, -1)
            curses.init_pair(C_MODAL, curses.COLOR_WHITE, curses.COLOR_BLACK)
            curses.init_pair(C_SHADE, curses.COLOR_WHITE, curses.COLOR_BLACK)
    except Exception:
        pass

    menu: list[tuple] = [
        ("header", "BUILD / CONVERT"),
        ("item", "Convert: build port from your Steam copy", _t_convert),
        ("item", "Update: port + app rebuild + patch check", _t_update),
        ("item", "Update app only: rebuild after Crosshair X update", _t_update_app),
        ("item", "Update port only: git pull --ff-only", _t_update_port),
        ("header", "STEAM"),
        ("item", "Add as non-Steam game in Steam", _t_add_steam),
        ("item", "Remove non-Steam game from Steam", _t_remove_steam),
        ("item", "Show existing non-Steam shortcuts", _t_steam_show),
        ("header", "PATCHES"),
        ("item", "Patches: check (dry-run drift)", _t_patch_check),
        ("item", "Patches: apply", _t_patch_apply),
        ("item", "Patches: revert", _t_patch_revert),
        ("header", "RUN"),
        ("item", "Launch port", _t_launch),
        ("item", "Launch port (as Steam would)", _t_launch_steam),
        ("header", "CURSOR"),
        ("item", "Cursor adapter: build (Go)", _t_cursor_build),
        ("header", "AUTOSTART"),
        ("item", "Autostart: enable at login (XDG)", _t_autostart_install),
        ("item", "Autostart: disable", _t_autostart_remove),
        ("item", "Autostart: show", _t_autostart_show),
        ("header", "DIAGNOSTICS"),
        ("item", "Doctor: read-only health check", _t_doctor),
    ]
    selectable = [i for i, m in enumerate(menu) if m[0] == "item"]
    pos = 0

    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        # top header bar
        _addnstr(stdscr, 0, 0, " " * (w - 1), w - 1, _pair(C_TITLE))
        _addnstr(stdscr, 0, 1, _glyph("◆", "*"), 1, _pair(C_TITLE))
        _addcstr(stdscr, 0, "Crosshair X 15.5.6 · Linux Port · TUI", w, _pair(C_TITLE))
        # bottom hint bar
        hint = "↑/↓ or jk move · Enter select · q quit · own Steam copy, no piracy · Steam closed for shortcut edits"
        _addnstr(stdscr, h - 1, 0, " " * (w - 1), w - 1, _pair(C_HINT))
        _addcstr(stdscr, h - 1, hint, w, _pair(C_HINT))
        # bordered, centered menu panel
        px, py, pw, ph = 1, 2, max(4, w - 2), max(4, h - 3)
        _box(stdscr, py, px, ph, pw, title="menu", color=_pair(C_BORDER), title_color=_pair(C_ACCENT))
        cur_item = selectable[pos]
        y = py + 1
        inner_w = pw - 2
        # vertical centering of menu inside panel
        total_lines = len(menu)
        if total_lines < ph - 2:
            y += (ph - 2 - total_lines) // 2
        for i, m in enumerate(menu):
            if y >= py + ph - 1:
                break
            if m[0] == "header":
                _addcstr(stdscr, y, _glyph("── ", "-- ") + m[1] + _glyph(" ──", " --"),
                         inner_w, _pair(C_ACCENT) | curses.A_BOLD, x_min=px + 1)
                y += 1
            else:
                selected = (i == cur_item)
                marker = _glyph("▸ ", "> ") if selected else "  "
                label = marker + m[1]
                attr = (_pair(C_SEL) | curses.A_BOLD) if selected else 0
                _addcstr(stdscr, y, label, inner_w, attr, x_min=px + 1)
                y += 1
        stdscr.refresh()

        key = stdscr.getch()
        if key in (ord("q"), 27):
            return 0
        if key in (curses.KEY_UP, ord("k")):
            pos = (pos - 1) % len(selectable)
        elif key in (curses.KEY_DOWN, ord("j")):
            pos = (pos + 1) % len(selectable)
        elif key in (curses.KEY_ENTER, 10, 13):
            menu[cur_item][2](stdscr)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # "--cli" before any subcommand selects scriptable mode; curses is default.
    if not argv:
        return run_tui_entry()
    return run_cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())
