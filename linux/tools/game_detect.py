#!/usr/bin/env python3
"""Game detection (port-level, read-only, best-effort) for the Crosshair X Linux port.

Priority #2 after Steam-path discovery. On Windows, Crosshair X uses the
`wineventjs` native module for the active window + process list and matches
against a games database keyed on WINDOWS process names; on this port
`wineventjs` is a stub returning nothing, and the database holds Windows names
(e.g. cs2.exe, rustclient.exe), so app-level game detection does NOT work yet.

This standalone helper does NOT patch the application and does NOT inject
anything. It only READS Steam libraries + /proc + (optionally) asks a running
compositor for the active window. It can list installed games, detect running
games, and report the active window. No network. No writes. No piracy/anti-cheat.

App-level integration still needs: a Linux process-name mapping + a working
`wineventjs` on Linux (X11 _NET_ACTIVE_WINDOW / Wayland wlr-foreign-toplevel /
XDG activation) + wiring the app to read it. See STATUS.md. This tool is the
first, honest step; treat output as best-effort, not a guarantee.

Steam detection uses `steamapps/appmanifest_*.acf` (appid, name, installdir)
across all libraries from `steam_path.py`. Running-game matching is heuristic:
matches a Steam appid marker `steam_app_<appid>`, or process/comm/exe-stem
against the installed name or installdir (normalized alnum-lowercase). Steam
itself and Proton/Wine runtime processes are not filtered out; honest noise.

Usage:
    python3 linux/tools/game_detect.py list
    python3 linux/tools/game_detect.py running
    python3 linux/tools/game_detect.py active
    python3 linux/tools/game_detect.py json
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steam_path  # noqa: E402

APPID_MARKER = "steam_app_"


@dataclass
class Game:
    appid: str
    name: str
    installdir: str
    library: str
    install_path: str


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def list_installed() -> list[Game]:
    games: list[Game] = []
    seen: set[str] = set()
    for apps in steam_path.steamapps_dirs():
        try:
            entries = sorted(apps.iterdir())
        except OSError:
            continue
        for ent in entries:
            fn = ent.name
            if not (fn.startswith("appmanifest_") and fn.endswith(".acf")):
                continue
            text = steam_path._read(ent)
            appid = (steam_path.vdf_values(text, "appid") or [""])[0]
            name = (steam_path.vdf_values(text, "name") or [""])[0]
            installdir = (steam_path.vdf_values(text, "installdir") or [""])[0]
            if not appid:
                continue
            key = f"{appid}::{apps}"
            if key in seen:
                continue
            seen.add(key)
            install_path = apps / "common" / installdir
            games.append(Game(appid, name, installdir, str(apps), str(install_path)))
    games.sort(key=lambda g: g.name.lower())
    return games


def processes() -> list[tuple[int, str, str]]:
    """(pid, comm, cmdline) for processes we can read. No side effects."""
    out: list[tuple[int, str, str]] = []
    proc = Path("/proc")
    try:
        pids = [p for p in proc.iterdir() if p.name.isdigit()]
    except OSError:
        return out
    for p in pids:
        try:
            pid = int(p.name)
        except ValueError:
            continue
        try:
            comm = (p / "comm").read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            comm = ""
        try:
            raw = (p / "cmdline").read_bytes()
            cmd = raw.replace(b"\x00", b" ").decode("utf-8", "replace").strip()
        except OSError:
            cmd = ""
        out.append((pid, comm, cmd))
    out.sort(key=lambda x: x[0])
    return out


def running_games() -> list[dict]:
    installed = list_installed()
    procs = processes()
    results: list[dict] = []
    for g in installed:
        name_n = _norm(g.name)
        dir_n = _norm(g.installdir)
        marker = APPID_MARKER + g.appid
        for pid, comm, cmd in procs:
            comm_n = _norm(comm)
            exe = cmd.split()[0] if cmd.split() else ""
            exe_base = exe.rsplit("/", 1)[-1]
            exe_stem = exe_base.rsplit(".", 1)[0] if "." in exe_base else exe_base
            exe_n = _norm(exe_base)
            stem_n = _norm(exe_stem)
            hit = (
                marker in cmd
                or (name_n and (comm_n == name_n or stem_n == name_n or exe_n == name_n))
                or (dir_n and (comm_n == dir_n or stem_n == dir_n or exe_n == dir_n))
            )
            if hit:
                results.append({**asdict(g), "pid": pid, "process": comm})
                break
    return results


def _run(cmd: str, args: list[str]) -> str | None:
    exe = shutil.which(cmd)
    if not exe:
        return None
    try:
        p = subprocess.run([exe, *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout


def _json_field(text: str, key: str):
    try:
        # cheap shallow extract
        m = re.search(r'"' + re.escape(key) + r'"\s*:\s*("([^"\\]|\\.)*"|[^,}\s]+)', text)
        if not m:
            return None
        val = m.group(1)
        if val.startswith('"'):
            return json.loads(val)
        if val in ("true", "false"):
            return val == "true"
        return val
    except Exception:
        return None


def active_window() -> dict | None:
    """Best-effort active window (app + title). Uses compositor tools if present."""
    # Hyprland (this port's verified session), incl. 0.5x Lua
    out = _run("hyprctl", ["activewindow", "-j"])
    if out:
        title = _json_field(out, "title") or ""
        cls = _json_field(out, "class") or ""
        if title or cls:
            return {"app": cls, "title": title}
    # Sway
    out = _run("swaymsg", ["-t", "get_tree", "-r"])
    if out:
        for m in re.finditer(r'"focused"\s*:\s*true', out):
            window = out[max(0, m.start() - 600): m.start()]
            name = _json_field(window, "name") or ""
            app = _json_field(window, "app_id") or ""
            if name or app:
                return {"app": app, "title": name}
    # niri
    out = _run("niri", ["msg", "-j", "focused-window"])
    if out:
        title = _json_field(out, "title") or ""
        app = _json_field(out, "app_id") or ""
        if title or app:
            return {"app": app, "title": title}
    # X11
    wid = _run("xdotool", ["getactivewindow"])
    if wid and wid.strip():
        wid = wid.strip()
        title = (_run("xdotool", ["getwindowname", wid]) or "").strip()
        cls = (_run("xdotool", ["getwindowclassname", wid]) or "").strip()
        return {"app": cls, "title": title}
    return None


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "json"
    if cmd == "list":
        for g in list_installed():
            print(f"{g.appid}\t{g.name}\t{g.install_path}")
    elif cmd == "running":
        for g in running_games():
            print(f"{g['appid']}\t{g['name']}\t{g['pid']}\t{g['process']}")
    elif cmd == "active":
        w = active_window()
        if w:
            print(f"{w['app']}\t{w['title']}")
    else:
        print(json.dumps({
            "installed": [asdict(g) for g in list_installed()],
            "running": running_games(),
            "active": active_window(),
            "note": "best-effort port-level read-only detection; app-level game detection NOT wired (wineventjs stub; Windows game names); no injection/DRM change",
        }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
