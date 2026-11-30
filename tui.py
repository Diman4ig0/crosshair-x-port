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
        argv = ["bash", str(INSTALL)]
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
    has_shortcut = SHORTCUT_NAME in show.output or "Crosshair X" in show.output
    line(ok if has_shortcut else unk,
         f"non-Steam shortcut '{SHORTCUT_NAME}': "
         + ("present" if has_shortcut else "not confirmed"))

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


def _tui_main(stdscr) -> int:
    import curses

    curses.curs_set(0)
    stdscr.keypad(True)
    try:
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
        curses.init_pair(3, curses.COLOR_RED, -1)
        curses.init_pair(4, curses.COLOR_YELLOW, -1)
    except Exception:
        pass

    items = [
        ("Convert: build port from your Steam copy", _t_convert),
        ("Update: port + app rebuild + patch check", _t_update),
        ("Update app only: rebuild after Crosshair X update", _t_update_app),
        ("Update port only: git pull --ff-only", _t_update_port),
        ("Add as non-Steam game in Steam", _t_add_steam),
        ("Remove non-Steam game from Steam", _t_remove_steam),
        ("Show existing non-Steam shortcuts", _t_steam_show),
        ("Patches: check (dry-run drift)", _t_patch_check),
        ("Patches: apply", _t_patch_apply),
        ("Patches: revert", _t_patch_revert),
        ("Launch port", _t_launch),
        ("Launch port (as Steam would)", _t_launch_steam),
        ("Cursor adapter: build (Go)", _t_cursor_build),
        ("Doctor: read-only health check", _t_doctor),
    ]

    idx = 0
    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        title = " Crosshair X 15.5.6 - Linux Port - TUI "
        _addnstr(stdscr, 0, 0, title.ljust(w - 1), w - 1, curses.color_pair(1) | curses.A_BOLD)
        _addnstr(stdscr, 1, 0,
                 " arrows/jk move | Enter select | q/Esc quit | your own Steam copy; no piracy; Steam closed for shortcut edits ",
                 w - 1, curses.color_pair(4))
        for i, (label, _fn) in enumerate(items):
            y = 3 + i
            if y >= h - 2:
                break
            attr = curses.A_REVERSE if i == idx else 0
            _addnstr(stdscr, y, 2, f" {label} ", w - 4, attr)
        footer = f" repo: {ROOT} "
        _addnstr(stdscr, h - 1, 0, footer.ljust(w - 1), w - 1, curses.color_pair(1))
        stdscr.refresh()

        key = stdscr.getch()
        if key in (ord("q"), 27):
            return 0
        if key in (curses.KEY_UP, ord("k")):
            idx = (idx - 1) % len(items)
        elif key in (curses.KEY_DOWN, ord("j")):
            idx = (idx + 1) % len(items)
        elif key in (curses.KEY_ENTER, 10, 13):
            items[idx][1](stdscr)


def _addnstr(stdscr, y, x, s, n, attr=0) -> None:
    try:
        stdscr.addnstr(y, x, s, max(0, n), attr)
    except Exception:
        pass


def _screen(stdscr, title: str, body: str, color: int = 0) -> None:
    """Scrollable output screen. left/right or h/l scroll horizontally."""
    import curses

    lines = body.splitlines() or ["(no output)"]
    top = 0
    left = 0
    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        _addnstr(stdscr, 0, 0, f" {title} ".ljust(w - 1), w - 1,
                 curses.color_pair(1) | curses.A_BOLD)
        _addnstr(stdscr, 1, 0,
                 " up/down scroll | left/right h-scroll | q/Esc back ".ljust(w - 1),
                 w - 1, curses.color_pair(4))
        view_h = max(1, h - 3)
        for i in range(view_h):
            li = top + i
            if li >= len(lines):
                break
            _addnstr(stdscr, 2 + i, 0, lines[li][left:], w - 1, color)
        _addnstr(stdscr, h - 1, 0,
                 f" {top + 1}-{min(top + view_h, len(lines))}/{len(lines)} ".ljust(w - 1),
                 w - 1, curses.color_pair(1))
        stdscr.refresh()
        key = stdscr.getch()
        if key in (ord("q"), 27):
            return
        if key in (curses.KEY_UP, ord("k")):
            top = max(0, top - 1)
        elif key in (curses.KEY_DOWN, ord("j")):
            top = min(max(0, len(lines) - view_h), top + 1)
        elif key in (curses.KEY_PPAGE,):
            top = max(0, top - view_h)
        elif key in (curses.KEY_NPAGE,):
            top = min(max(0, len(lines) - view_h), top + view_h)
        elif key in (curses.KEY_LEFT, ord("h")):
            left = max(0, left - 4)
        elif key in (curses.KEY_RIGHT, ord("l")):
            left += 4


def _confirm(stdscr, question: str) -> bool:
    import curses
    h, w = stdscr.getmaxyx()
    _addnstr(stdscr, h - 1, 0, f" {question} [y/N] ".ljust(w - 1), w - 1,
             curses.color_pair(3) | curses.A_BOLD)
    stdscr.refresh()
    key = stdscr.getch()
    return key in (ord("y"), ord("Y"))


def _show_result(stdscr, res: Result) -> None:
    import curses
    status = "OK" if res.ok else "FAILED"
    _screen(stdscr, f"{res.title} [{status} exit={res.code}]", res.output,
            curses.color_pair(2) if res.ok else curses.color_pair(3))


def _t_convert(stdscr) -> None:
    _screen(stdscr, "Convert", "Building app/ from your Steam Crosshair X...\n\n"
            "auto-discovered app.asar will be used; see output.\n\nworking...")
    _show_result(stdscr, act_convert(None))


def _t_update(stdscr) -> None:
    if not _confirm(stdscr, "Update port (git pull) + rebuild app + patch check?"):
        return
    _screen(stdscr, "Update", "working...")
    r1 = act_update_port()
    r2 = act_update_app(None)
    body = "===== port update =====\n" + r1.output + "\n===== app rebuild =====\n" + r2.output
    _show_result(stdscr, Result(r1.ok and r2.ok, "Update", body, r2.code))


def _t_update_app(stdscr) -> None:
    if not _confirm(stdscr, "Rebuild app/ from Steam (re-unpack + patch)?"):
        return
    _screen(stdscr, "Update app", "working...")
    _show_result(stdscr, act_update_app(None))


def _t_update_port(stdscr) -> None:
    _screen(stdscr, "Update port", "working...")
    _show_result(stdscr, act_update_port())


def _t_add_steam(stdscr) -> None:
    if steam_running():
        _screen(stdscr, "Add non-Steam game",
                "Steam is RUNNING.\n\nClose Steam completely, then try again.\n"
                "Steam rewrites shortcuts.vdf on exit and would lose the edit.\n")
        return
    if not _confirm(stdscr, "Add non-Steam game 'Crosshair X (Linux)'? (Steam closed)"):
        return
    _screen(stdscr, "Add non-Steam game", "working...")
    _show_result(stdscr, act_add_steam())


def _t_remove_steam(stdscr) -> None:
    if steam_running():
        _screen(stdscr, "Remove non-Steam game",
                "Steam is RUNNING. Close Steam completely, then try again.\n")
        return
    if not _confirm(stdscr, f"Remove non-Steam shortcut '{SHORTCUT_NAME}'?"):
        return
    _screen(stdscr, "Remove non-Steam game", "working...")
    _show_result(stdscr, act_remove_steam())


def _t_steam_show(stdscr) -> None:
    _screen(stdscr, "Non-Steam shortcuts", "working...")
    _show_result(stdscr, act_steam_show())


def _t_patch_check(stdscr) -> None:
    _show_result(stdscr, act_patches("check"))


def _t_patch_apply(stdscr) -> None:
    if not _confirm(stdscr, "Apply bundle patches? (apply.py has backup; 'check' first is safer)"):
        return
    _show_result(stdscr, act_patches("apply"))


def _t_patch_revert(stdscr) -> None:
    if not _confirm(stdscr, "Revert all applied bundle patches?"):
        return
    _show_result(stdscr, act_patches("revert"))


def _t_launch(stdscr) -> None:
    _show_result(stdscr, act_launch(False))


def _t_launch_steam(stdscr) -> None:
    _show_result(stdscr, act_launch(True))


def _t_cursor_build(stdscr) -> None:
    _screen(stdscr, "Cursor adapter", "building...")
    _show_result(stdscr, act_cursor_build())


def _t_doctor(stdscr) -> None:
    _screen(stdscr, "Doctor", doctor())


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # "--cli" before any subcommand selects scriptable mode; curses is default.
    if not argv:
        return run_tui_entry()
    return run_cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())
