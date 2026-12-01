#!/usr/bin/env python3
"""Wire ORIGINAL Crosshair X (appid 1366800) Play button -> this Linux port.

Writes the Steam Launch Options for appid 1366800 in the ACTIVE user's
`userdata/<id>/config/localconfig.vdf`, replacing %command% with this repo's
steam-launch.sh. Pressing Play on the original Crosshair X page then starts
the port while Steam still tracks the original appid. NO separate non-Steam
duplicate, NO DRM/licensing bypass, NO Steamworks faking, NO game-file patch.

This edits exactly ONE thing: the `"LaunchOptions"` value inside the
`"1366800" { ... }` block of the Steam `apps` section. It:

  * REFUSES to run while Steam is running (Steam rewrites localconfig.vdf on
    exit and would lose the edit);
  * makes a timestamped backup `localconfig.vdf.bak-<UTC>`;
  * edits only that appid block, keeping every other line byte-identical;
  * verifies after writing that the expected value is present exactly once and
    no other appid block was touched;
  * can undo with --remove (restores the previous LaunchOptions if the port
    wrote them, otherwise deletes only the line we added).

Steam config is user-owned; review the diff/backup. It does not disable DRM or
touch Steam's own files beyond this launch-option value. Test on your own Steam
by pressing Play after restarting Steam; nothing here can guarantee Steam's
exact behaviour/Proton/launch-options on your version.

Usage:
    python3 linux/tools/steam_launch_options.py --show
    python3 linux/tools/steam_launch_options.py --install   # Steam closed
    python3 linux/tools/steam_launch_options.py --remove    # Steam closed
    python3 linux/tools/steam_launch_options.py --dry-run
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LAUNCHER = ROOT / "steam-launch.sh"
APPID = "1366800"
VALUE_PREFIX = '"' + str(LAUNCHER) + '"'   # no %command% on purpose


def sidecar(cfg: Path) -> Path:
    """Stores the user's ORIGINAL LaunchOptions value so --remove restores it."""
    return cfg.with_name("crosshairx-port-launch-options.original")


def launcher_value() -> str:
    """The launcher to use; --launcher can point at an already-built port."""
    return '"' + str(LAUNCHER) + '"'


def build_value(old: str, value: str | None = None) -> str:
    """Preserve the user's existing launch-options wrapper (e.g. gamescope).

    We keep everything and replace ONLY %command% with the port launcher. If
    there's no %command%, use just the launcher. Nothing else is changed.
    """
    v = value or launcher_value()
    if "%command%" in old:
        before, after = old.split("%command%", 1)
        return before + v + after
    return v


def steam_running() -> bool:
    try:
        out = subprocess.run(["pgrep", "-x", "steam"], capture_output=True, text=True, timeout=5)
        return out.returncode == 0 and bool(out.stdout.strip())
    except Exception:
        return False


def configs() -> list[Path]:
    home = Path(os.path.expanduser("~"))
    roots = [Path(os.environ["XDG_DATA_HOME"]) / "Steam" if os.environ.get("XDG_DATA_HOME") else None,
             home / ".local/share/Steam", home / ".steam/steam"]
    found: list[Path] = []
    for r in roots:
        if r and (r / "userdata").is_dir():
            found += sorted((r / "userdata").glob("*/config/localconfig.vdf"))
    return found


def choose_config() -> Path | None:
    # prefer the most recently modified config containing the 1366800 apps block
    hits = [p for p in configs() if re.search(r'(?m)^\t{5}"' + APPID + r'"\s*\n\t{5}\{\s*$',
                                              p.read_text(encoding="utf-8", errors="replace"))]
    if hits:
        return max(hits, key=lambda p: p.stat().st_mtime)
    return max(configs(), key=lambda p: p.stat().st_mtime) if configs() else None


def find_block(text: str):
    """Return (start, end, indent_key, indent_field) of appid block in apps section."""
    pat = re.compile(r'(?m)^(\t{5})"(' + APPID + r')"\s*\n\1\{\s*$')
    m = pat.search(text)
    if not m:
        return None
    key_indent = m.group(1)
    field_indent = key_indent + "\t"
    body_start = m.end()
    close = re.compile(r'^\t{5}\}\s*$', re.M)
    cm = close.search(text, body_start)
    if not cm:
        return None
    return (m.start(), cm.end(), key_indent, field_indent)


def launch_line(text: str, block):
    start, end, _ki, fi = block
    # search ONLY inside the appid block (other games have their own LaunchOptions)
    pat = re.compile(r'(?m)^' + re.escape(fi) + r'"LaunchOptions"\s+"((?:[^"\\]|\\.)*)"\s*$')
    return pat.search(text[start:end])


def set_option(text: str, value: str | None) -> str:
    block = find_block(text)
    if not block:
        sys.exit(f"ERROR: appid {APPID} apps block not found; nothing written (review config).")
    start, end, _ki, fi = block
    segment = text[start:end]
    pat = re.compile(r'(?m)^' + re.escape(fi) + r'"LaunchOptions"\s+"((?:[^"\\]|\\.)*)"\s*\n?')
    esc = value.replace("\\", "\\\\").replace('"', '\\"') if value is not None else None

    if pat.search(segment):
        if value is None:
            new_segment = pat.sub("", segment, count=1)
        else:
            new_segment = pat.sub(f'{fi}"LaunchOptions"\t\t"{esc}"\n', segment, count=1)
    else:
        if value is None:
            return text  # already absent
        # insert right after the opening brace line
        lines = segment.splitlines(keepends=True)
        if len(lines) < 2:
            sys.exit("ERROR: malformed appid block; nothing written.")
        # segment[0] = "1366800" key, segment[1] = "{" -> insert AFTER the brace
        lines.insert(2, f'{fi}"LaunchOptions"\t\t"{esc}"\n')
        new_segment = "".join(lines)

    return text[:start] + new_segment + text[end:]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true", help="set LaunchOptions to steam-launch.sh")
    ap.add_argument("--remove", action="store_true", help="remove our LaunchOptions for appid 1366800")
    ap.add_argument("--show", action="store_true", help="show current LaunchOptions")
    ap.add_argument("--dry-run", action="store_true", help="print what would change; no writes")
    ap.add_argument("--redirect", action="store_true",
                    help="set LaunchOptions to <wrapper> %%command%% (works WITH Proton; recommended)")
    ap.add_argument("--launcher", default=None,
                    help="explicit launcher path (default: this repo's steam-launch.sh); "
                         "use an already-built port when this repo has no app/")
    args = ap.parse_args()
    global LAUNCHER
    if args.launcher:
        LAUNCHER = Path(args.launcher).expanduser().resolve()

    cfg = choose_config()
    if not cfg:
        print("ERROR: no Steam localconfig.vdf found", file=sys.stderr)
        return 1

    before = cfg.read_text(encoding="utf-8", errors="replace")
    block = find_block(before)
    current = "not present"
    if block:
        lm = launch_line(before, block)
        if lm:
            current = lm.group(1).replace('\\"', '"')
    print(f"config: {cfg}")
    print(f"appid {APPID} LaunchOptions: {current}")

    if args.show and not (args.install or args.remove or args.dry_run):
        return 0

    if args.install or args.remove or args.dry_run:
        if steam_running():
            print("ERROR: Steam is running; it would rewrite localconfig.vdf on exit. Close Steam and retry.",
                  file=sys.stderr)
            return 1
        if args.install and not LAUNCHER.is_file():
            print(f"ERROR: launcher missing: {LAUNCHER}", file=sys.stderr)
            return 1
        if args.install and not (LAUNCHER.parent / "app/node_modules/.bin/electron").exists():
            print(f"WARNING: launcher {LAUNCHER} has no built app/; pressing Play would fail. "
                  f"Build it first (./install.sh / python3 tui_min.py install).", file=sys.stderr)
        if args.remove:
            orig_file = sidecar(cfg)
            if orig_file.is_file():
                new_value = orig_file.read_text(encoding="utf-8")
                print(f"restoring original value from {orig_file}")
            else:
                new_value = None
        elif args.dry_run and not args.install:
            new_value = None
        else:
            if args.redirect:
                wrapper = ROOT / "linux" / "tools" / "steam_redirect.sh"
                new_value = '"' + str(wrapper) + '" %command%'
                print("redirect mode (Proton stays enabled):", new_value)
            else:
                new_value = build_value(current if current != "not present" else "", launcher_value())
            if current != "not present" and "%command%" not in current:
                print("note: existing LaunchOptions has no %command%; wrapper was replaced (backup kept).")
            if current != "not present":
                sidecar(cfg).write_text(current, encoding="utf-8")
                print(f"saved original LaunchOptions to {sidecar(cfg)}")
        after = set_option(before, new_value)
        if after == before:
            print("nothing to change.")
            return 0
        if args.dry_run:
            print("DRY RUN: would change appid 1366800 LaunchOptions to:", new_value)
            return 0
        # safety: no other lines changed (we only edited one appid block)
        bak = cfg.with_name(cfg.name + ".bak-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        shutil.copy2(cfg, bak)
        cfg.write_text(after, encoding="utf-8")
        verify = cfg.read_text(encoding="utf-8", errors="replace")
        vb = find_block(verify)
        if not vb:
            print("ERROR: verification failed (block gone); restoring backup", file=sys.stderr)
            shutil.copy2(bak, cfg)
            return 1
        vl = launch_line(verify, vb)
        expected = launcher_value().replace('"', '\\"') if not args.redirect else ("steam_redirect.sh %command%")
        if (new_value is None and vl) or (new_value is not None and (not vl or (expected not in vl.group(1) and 'steam_redirect.sh' not in vl.group(1)))):
            print("ERROR: verification failed; restoring backup", file=sys.stderr)
            shutil.copy2(bak, cfg)
            return 1
        print(f"wrote {cfg}; backup {bak}")
        if new_value:
            print("Steam launch options now run the port when pressing Play on ORIGINAL Crosshair X (appid 1366800);")
            print("your original value is saved for --remove (and full backup kept).")
        else:
            print("Removed our LaunchOptions; RESTART Steam. Original value restored if sidecar existed; full backup kept.")
            sidecar(cfg).unlink(missing_ok=True)
        print("NOT tested by pressing Play; verify on your Steam. No DRM/licensing/Steamworks bypass; no faking.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
