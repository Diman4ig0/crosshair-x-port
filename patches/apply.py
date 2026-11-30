#!/usr/bin/env python3
"""Apply and revert the targeted Crosshair X bundle patches.

The bundle app/out/main/index.js arrives from Steam already built and obfuscated.
It cannot be rebuilt, and rewriting it means losing the application logic. So
every change is described in patches.json as an exact string replacement and
applied from here.

Usage:
    python3 patches/apply.py --check    # show what would change, touch nothing
    python3 patches/apply.py            # apply
    python3 patches/apply.py --revert   # revert the applied ones

The script is idempotent: a patch that is already applied is recognised by the
presence of `replace` in the file and is not applied twice. A patch where the
file contains neither `find` nor `replace` counts as lost, most likely because
the bundle was updated, and that must not be skipped silently.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATCHES = Path(__file__).resolve().parent / "patches.json"
STATE = Path(__file__).resolve().parent / ".applied.json"
BACKUP = Path(__file__).resolve().parent / "backup"

# Exit codes: 0 fine, 1 error, 2 drift detected (--check).
OK, FAIL, DRIFT = 0, 1, 2


def load() -> dict:
    with PATCHES.open(encoding="utf-8") as fh:
        return json.load(fh)


def target(rel: str) -> Path:
    p = (ROOT / rel).resolve()
    # A patch must not escape the project directory.
    if not str(p).startswith(str(ROOT)):
        sys.exit(f"ERROR: patch path escapes the project: {rel}")
    return p


def read(rel: str) -> str:
    p = target(rel)
    if not p.is_file():
        # The archive ships the delta only, so the unpacked bundle is not here
        # until install.sh has run. Say that instead of raising a traceback.
        sys.exit(
            f"ERROR: {rel} not found.\n"
            f"This archive contains only the changes, not the application code.\n"
            f"Run ./install.sh first, it unpacks the bundle from the Steam copy."
        )
    return p.read_text(encoding="utf-8")


def write(rel: str, text: str) -> None:
    p = target(rel)
    BACKUP.mkdir(parents=True, exist_ok=True)
    if not (BACKUP / p.name).exists():
        shutil.copy2(p, BACKUP / p.name)
    p.write_text(text, encoding="utf-8")


def apply_patch(patch: dict, do_it: bool) -> str:
    """Returns a status: applied / already / missing."""
    text = read(patch["file"])
    find, replace = patch["find"], patch["replace"]

    if find in text:
        if not do_it:
            return "pending"
        count = text.count(find)
        if count != 1:
            # Several occurrences, so a replace-all could damage the wrong place.
            # Refuse, so that a human decides.
            sys.exit(
                f"ERROR: patch {patch['id']}: {count} occurrences, expected 1. "
                f"Refine the string in patches.json."
            )
        write(patch["file"], text.replace(find, replace, 1))
        return "applied"

    if replace in text:
        return "already"

    return "missing"


def revert_patch(patch: dict) -> str:
    text = read(patch["file"])
    find, replace = patch["find"], patch["replace"]
    if replace in text:
        write(patch["file"], text.replace(replace, find, 1))
        return "reverted"
    return "not-applied"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="show changes only")
    ap.add_argument("--revert", action="store_true", help="revert applied patches")
    args = ap.parse_args()

    data = load()
    patches = data["patches"]

    if args.revert:
        print("Reverting patches:")
        for patch in patches:
            print(f"  {patch['id']:<28} {revert_patch(patch)}")
        if STATE.exists():
            STATE.unlink()
        print("Done.")
        return OK

    print(f"Patches in manifest: {len(patches)}")
    print(f"Mode: {'check' if args.check else 'apply'}\n")

    drift = False
    for patch in patches:
        status = apply_patch(patch, do_it=not args.check)
        mark = {"applied": "APPLIED", "already": "already applied",
                "pending": "pending", "missing": "NOT FOUND"}[status]
        if status == "missing":
            drift = True
            note = "anchor lost, the bundle changed; check the string by hand"
        elif status == "pending":
            note = patch["reason"].split(". ")[0] + "."
        else:
            note = ""
        print(f"  [{mark:>13}] {patch['id']:<26} {patch['status']}")
        if note:
            print(f"                 {note}")

    if args.check:
        print("\nCheck mode: no files were changed.")
    if drift:
        print("\nSome anchors are lost, see patches/patches.json.")
        return DRIFT
    return OK


if __name__ == "__main__":
    sys.exit(main())
