#!/usr/bin/env python3
"""Wire the ORIGINAL Crosshair X (appid 1366800) Play button to this Linux port.

Edits exactly one value in Steam's `userdata/<id>/config/localconfig.vdf`:
`"LaunchOptions"` inside the `"1366800" { ... }` block of the `apps` section.
NO game files are patched; NO Steam DRM/licensing bypass; NO Steamworks faking.
Steam MUST be closed (it rewrites localconfig on exit).

Modes:
  --show              print current LaunchOptions, no writes
  --install           set LaunchOptions to the port launcher (keep existing wrapper)
  --redirect          RECOMMENDED: set LaunchOptions to
                      <steam_redirect.sh> %command% (works WITH Proton; wrapper
                      drops the original command/args and execs the port)
  --remove            restore the value recorded before the first port install
  --dry-run           compute + print; NO filesystem writes at all

Safety: fail-closed Steam check (also immediately before replace), atomic write
(temp + fsync + os.replace), timestamped backup, sidecar with the ORIGINAL value
written only once, exact verification, and a diff check that nothing outside the
appid block changed. Existing wrapper (mangohud/gamescope prefix + suffix around
%command%) is preserved in both --install and --redirect.

Usage:
  python3 linux/tools/steam_launch_options.py --show
  python3 linux/tools/steam_launch_options.py --redirect --launcher /path/to/steam-launch.sh
  python3 linux/tools/steam_launch_options.py --remove
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
APPID = "1366800"


def sidecar(cfg: Path) -> Path:
    return cfg.with_name("crosshairx-port-launch-options.original.json")


def launcher_value(launcher: Path) -> str:
    s = str(launcher)
    return f'"{s}"' if any(c.isspace() for c in s) else s


def build_value(old: str, replacement: str) -> str:
    """Preserve an existing wrapper: prefix + replacement + suffix."""
    if "%command%" in old:
        before, after = old.split("%command%", 1)
        return before + replacement + after
    return replacement


def steam_running() -> bool:
    """FAIL CLOSED: if we can't check, treat Steam as running and refuse."""
    try:
        out = subprocess.run(["pgrep", "-x", "steam"], capture_output=True, text=True, timeout=5)
    except Exception as exc:
        print(f"ERROR: cannot check Steam state ({exc}); refusing to edit Steam config.",
              file=sys.stderr)
        return True
    return out.returncode == 0 and bool(out.stdout.strip())


def steam_roots() -> list[Path]:
    """Include the roots steam_path.py knows (XDG_DATA_HOME, Flatpak, STEAM_DIR)."""
    h = Path(os.path.expanduser("~"))
    roots: list[Path] = []
    if os.environ.get("STEAM_DIR"):
        roots.append(Path(os.environ["STEAM_DIR"]))
    if os.environ.get("XDG_DATA_HOME"):
        roots.append(Path(os.environ["XDG_DATA_HOME"]) / "Steam")
    roots += [
        h / ".local/share/Steam",
        h / ".steam/steam",
        h / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        h / ".var/app/com.valvesoftware.Steam/data/Steam",
    ]
    seen: set[str] = set()
    out: list[Path] = []
    for r in roots:
        if r.is_dir() and str(r) not in seen:
            seen.add(str(r))
            out.append(r)
    return out


def configs() -> list[Path]:
    found: list[Path] = []
    for root in steam_roots():
        found += sorted((root / "userdata").glob("*/config/localconfig.vdf"))
    return found


def appid_block(text: str):
    """Locate the appid block structurally-ish; indentation is detected, not fixed at 5 tabs."""
    m = re.search(r'(?m)^(\t+)"' + APPID + r'"[ \t]*\n\1\{[ \t]*$', text)
    if not m:
        return None
    indent = m.group(1)
    field_indent = indent + "\t"
    close = re.compile(r'^' + re.escape(indent) + r'\}[ \t]*$', re.M)
    cm = close.search(text, m.end())
    if not cm:
        return None
    return m.start(), cm.end(), field_indent


def current_value(text: str) -> str | None:
    block = appid_block(text)
    if not block:
        return None
    start, end, fi = block
    lm = re.search(r'(?m)^' + re.escape(fi) + r'"LaunchOptions"[ \t]+"((?:[^"\\]|\\.)*)"[ \t]*$',
                   text[start:end])
    if not lm:
        return None
    return lm.group(1).replace('\\"', '"').replace('\\\\', '\\')


def set_option(text: str, value: str | None) -> str:
    block = appid_block(text)
    if not block:
        raise ValueError(f"appid {APPID} block not found; nothing written")
    start, end, fi = block
    segment = text[start:end]
    pat = re.compile(r'(?m)^' + re.escape(fi) + r'"LaunchOptions"[ \t]+"((?:[^"\\]|\\.)*)"[ \t]*\n?')
    esc = value.replace("\\", "\\\\").replace('"', '\\"') if value is not None else None

    if pat.search(segment):
        if value is None:
            new_segment = pat.sub("", segment, count=1)
        else:
            # lambda avoids re.sub interpreting backslashes in the template
            new_segment = pat.sub(lambda _m: f'{fi}"LaunchOptions"\t\t"{esc}"\n', segment, count=1)
    else:
        if value is None:
            return text
        lines = segment.splitlines(keepends=True)
        if len(lines) < 2:
            raise ValueError("malformed appid block")
        lines.insert(2, f'{fi}"LaunchOptions"\t\t"{esc}"\n')
        new_segment = "".join(lines)
    return text[:start] + new_segment + text[end:]


def atomic_write_text(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_sidecar(cfg: Path) -> dict:
    try:
        data = json.loads(sidecar(cfg).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        pass
    # migration from the earlier plain-text sidecar
    legacy = cfg.with_name("crosshairx-port-launch-options.original")
    try:
        text = legacy.read_text(encoding="utf-8").strip()
        return {"original": text if text else None, "written": current_value(cfg.read_text(encoding="utf-8", errors="replace"))}
    except (OSError, ValueError):
        return {}


def write_sidecar_once(cfg: Path, original: str | None, written: str) -> dict:
    """NEVER overwrite a prior original; repeated installs are safe."""
    data = read_sidecar(cfg)
    if data:
        if data.get("written") != written:
            raise ValueError("sidecar records a different port value; refuse to overwrite "
                             f"{sidecar(cfg)} (remove it manually if you intend a fresh baseline)")
        return data
    data = {"original": original, "written": written,
            "timestamp": datetime.now(timezone.utc).isoformat()}
    atomic_write_text(sidecar(cfg), json.dumps(data, indent=2, sort_keys=True) + "\n")
    return data


def choose_config(profile: str | None = None) -> Path | None:
    all_cfgs = configs()
    if profile:
        hits = [p for p in all_cfgs if p.parts[-3] == profile]
        if not hits:
            return None
        return hits[0]
    hits = [p for p in all_cfgs if appid_block(p.read_text(encoding="utf-8", errors="replace"))]
    # same profile can appear through symlinked Steam roots; de-duplicate it
    uniq: dict[str, Path] = {}
    for p in hits:
        uniq.setdefault(p.parts[-3], p.resolve())
    hits = list(uniq.values())
    if len(hits) > 1:
        names = ", ".join(p.parts[-3] for p in hits)
        print(f"ERROR: appid {APPID} in several Steam profiles ({names}); use --profile <id>",
              file=sys.stderr)
        return None
    if hits:
        return hits[0]
    return None  # never write to a config without our appid block


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true", help="port launcher, preserving existing wrapper")
    ap.add_argument("--redirect", action="store_true",
                    help="RECOMMENDED: wrapper + %%command%% (works with Proton)")
    ap.add_argument("--remove", action="store_true", help="restore original value from sidecar")
    ap.add_argument("--show", action="store_true", help="print current LaunchOptions")
    ap.add_argument("--dry-run", action="store_true", help="no filesystem writes")
    ap.add_argument("--launcher", default=None, help="port launcher path (default: this repo's steam-launch.sh)")
    ap.add_argument("--profile", default=None, help="Steam userdata id when multiple profiles have this appid")
    args = ap.parse_args()

    if sum([args.install, args.redirect, args.remove, args.show]) > 1:
        ap.error("choose only one of --install / --redirect / --remove / --show")

    launcher = Path(args.launcher).expanduser().resolve() if args.launcher else ROOT / "steam-launch.sh"
    cfg = choose_config(args.profile)
    if not cfg:
        print(f"ERROR: no Steam profile config with appid {APPID} found", file=sys.stderr)
        return 1
    before = cfg.read_text(encoding="utf-8", errors="replace")
    old = current_value(before)
    print(f"config: {cfg}")
    print(f"appid {APPID} LaunchOptions: {old if old is not None else 'not present'}")

    if args.show:
        return 0

    if steam_running():
        print("ERROR: Steam is running (or state unknown). Close Steam and retry.", file=sys.stderr)
        return 1

    sidecar_data = read_sidecar(cfg)
    if args.remove:
        if not sidecar_data:
            print("ERROR: no sidecar with an original value; refusing to delete unknown LaunchOptions.",
                  file=sys.stderr)
            return 1
        new_value = sidecar_data.get("original")  # may be None => remove our line
        print(f"restoring original from {sidecar(cfg)}")
    elif args.install or args.redirect:
        base_old = old or ""
        # If the current value is what the port previously wrote, build the new
        # value from the recorded ORIGINAL, not from our own written value.
        if sidecar_data and old == sidecar_data.get("written"):
            base_old = sidecar_data.get("original") or ""
        if not launcher.is_file():
            print(f"ERROR: launcher not found: {launcher}", file=sys.stderr)
            return 1
        if not (launcher.parent / "app/node_modules/.bin/electron").exists():
            print(f"WARNING: no built app/ next to {launcher}; Play would fail. Build first.",
                  file=sys.stderr)
        if args.redirect:
            wrapper = ROOT / "linux" / "tools" / "steam_redirect.sh"
            if args.launcher:
                print("note: --redirect always uses steam_redirect.sh; --launcher is ignored here.",
                      file=sys.stderr)
            new_value = build_value(base_old, f'"{wrapper}" %command%')
            print("redirect mode (Proton stays enabled):", new_value)
        else:
            new_value = build_value(base_old, launcher_value(launcher))
    else:
        ap.error("one of --show/--install/--redirect/--remove is required")
        return 2

    try:
        after = set_option(before, new_value)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if after == before:
        print("nothing to change.")
        return 0
    if args.dry_run:
        print("DRY RUN: would set appid LaunchOptions to:", new_value)
        return 0

    # re-check immediately before writing (TOCTOU) and write atomically
    if steam_running():
        print("ERROR: Steam started while editing; refusing to write.", file=sys.stderr)
        return 1
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ") + f"-{os.getpid()}"
    bak = cfg.with_name(cfg.name + ".bak-" + stamp)
    atomic_write_text(bak, before)
    try:
        atomic_write_text(cfg, after)
    except OSError as exc:
        print(f"ERROR: write failed; restoring from {bak}: {exc}", file=sys.stderr)
        atomic_write_text(cfg, before)
        return 1

    # exact verification + nothing outside the appid block changed
    verify = cfg.read_text(encoding="utf-8", errors="replace")
    vb, va = appid_block(before), appid_block(verify)
    got = current_value(verify)
    expected = new_value
    ok = vb is not None and va is not None and got == expected and \
        before[:vb[0]] == verify[:va[0]] and before[vb[1]:] == verify[va[1]:]
    if not ok:
        print(f"ERROR: verification failed (got {got!r}, expected {expected!r}); restoring backup",
              file=sys.stderr)
        atomic_write_text(cfg, before)
        return 1

    if not args.remove:
        try:
            write_sidecar_once(cfg, old, new_value)
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            atomic_write_text(cfg, before)
            return 1
    else:
        sidecar(cfg).unlink(missing_ok=True)

    print(f"wrote {cfg}; backup {bak}")
    print("RESTART Steam, then press Play on ORIGINAL Crosshair X (appid 1366800).")
    print("No DRM/licensing bypass; no Steamworks faking. Play not tested here.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
