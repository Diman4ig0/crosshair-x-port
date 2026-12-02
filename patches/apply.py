#!/usr/bin/env python3
"""Apply and revert the targeted Crosshair X bundle patches — transactional.

The bundle app/out/main/index.js arrives from Steam already built and obfuscated.
It cannot be rebuilt; every change is an exact string replacement from
patches.json. Safety rules (after audit):

  * PREFLIGHT ALL patches in memory first. If any anchor is missing, ambiguous,
    or both old+new are present, NOTHING is written (no partial patching).
  * Atomic writes: temp file in the same directory + fsync + os.replace.
  * Backups are keyed by the file's RELATIVE path (not basename) and refreshed
    when the bundle hash changes, so a Steam update cannot leave a stale backup.
  * .applied.json is actually written with applied ids + bundle hashes.
  * revert restores from backup when available; otherwise inverts with strict
    count checks. --check and --revert together are rejected.

Usage:
    python3 patches/apply.py --check    # dry-run, no writes
    python3 patches/apply.py            # apply (transactional)
    python3 patches/apply.py --revert   # revert to backups
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATCHES = Path(__file__).resolve().parent / "patches.json"
STATE = Path(__file__).resolve().parent / ".applied.json"
BACKUP = Path(__file__).resolve().parent / "backup"

OK, FAIL, DRIFT = 0, 1, 2


def die(msg: str, code: int = FAIL) -> "NoReturn":  # type: ignore[valid-type]
    print(msg, file=sys.stderr)
    raise SystemExit(code)


def load() -> list[dict]:
    try:
        data = json.loads(PATCHES.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        die(f"ERROR: cannot read {PATCHES}: {exc}")
    patches = data.get("patches") if isinstance(data, dict) else None
    if not isinstance(patches, list) or not patches:
        die("ERROR: patches.json must contain a non-empty 'patches' list")
    ids: set[str] = set()
    required = ("id", "file", "find", "replace", "reason", "status")
    for p in patches:
        missing = [k for k in required if not isinstance(p.get(k), str) or not p[k]]
        if missing:
            die(f"ERROR: invalid patch entry, missing fields: {missing}")
        if p["id"] in ids:
            die(f"ERROR: duplicate patch id: {p['id']}")
        ids.add(p["id"])
        if p["find"] == p["replace"]:
            die(f"ERROR: patch {p['id']}: find == replace")
    return patches


def target(rel: str) -> Path:
    if not isinstance(rel, str) or ".." in Path(rel).parts or os.path.isabs(rel):
        die(f"ERROR: unsafe patch path: {rel}")
    root = ROOT.resolve()
    p = (root / rel).resolve()
    # is_relative_to avoids prefix collisions (/proj vs /proj-evil)
    if not p.is_relative_to(root):
        die(f"ERROR: patch path escapes the project: {rel}")
    return p


def read(rel: str) -> str:
    p = target(rel)
    if not p.is_file():
        die(f"ERROR: {rel} not found.\n"
            f"This archive contains only the changes, not the application code.\n"
            f"Run ./install.sh first, it unpacks the bundle from the Steam copy.")
    try:
        return p.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        die(f"ERROR: cannot read {rel}: {exc}")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def atomic_write(path: Path, text: str) -> None:
    """Same-dir temp file + flush + fsync + os.replace. No truncated files."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmpname = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmpname, path)
        try:
            dir_fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass  # some filesystems don't allow directory fsync
    except Exception:
        try:
            os.unlink(tmpname)
        except OSError:
            pass
        raise


def load_state() -> dict:
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(applied: list[str], hashes: dict[str, str]) -> None:
    state = {
        "applied": applied,
        "bundle_hashes": hashes,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": 2,
    }
    atomic_write(STATE, json.dumps(state, indent=2, sort_keys=True) + "\n")


def backup_path(rel: str) -> Path:
    # mirror relative path, so two files named index.js cannot collide
    return BACKUP / rel


def preflight(patches: list[dict], texts: dict[str, str]) -> tuple[dict[str, str], list[tuple[str, str]]]:
    """Stage every replacement in memory; return (staged texts, statuses).

    status: pending / already / ambiguous / both / missing
    """
    staged = dict(texts)
    statuses: list[tuple[str, str]] = []
    for p in patches:
        rel, find, replace = p["file"], p["find"], p["replace"]
        text = staged.get(rel)
        if text is None:
            statuses.append((p["id"], "missing"))
            continue
        c_find = text.count(find)
        c_replace = text.count(replace)
        if c_find == 1 and c_replace == 0:
            staged[rel] = text.replace(find, replace, 1)
            statuses.append((p["id"], "pending"))
        elif c_find == 0 and c_replace >= 1:
            statuses.append((p["id"], "already"))
        elif c_find > 1:
            statuses.append((p["id"], "ambiguous"))
        elif c_find == 1 and c_replace >= 1:
            statuses.append((p["id"], "both"))
        else:
            statuses.append((p["id"], "missing"))
    return staged, statuses


def print_statuses(patches: list[dict], statuses: list[tuple[str, str]]) -> None:
    marks = {"pending": "pending", "already": "already applied", "ambiguous": "AMBIGUOUS",
             "both": "OLD+NEW", "missing": "NOT FOUND"}
    notes = {"missing": "anchor lost, the bundle changed; check the string by hand",
             "ambiguous": "several occurrences, refine the string in patches.json",
             "both": "old and new strings present; decide by hand"}
    for p, (pid, status) in zip(patches, statuses):
        print(f"  [{marks[status]:>15}] {pid:<26} {p['status']}")
        if status in notes:
            print(f"                 {notes[status]}")


def revert(patches: list[dict]) -> int:
    state = load_state()
    applied = set(state.get("applied", []))
    print("Reverting patches:")
    # 1) restore from pristine backups when state knows about the file
    restored: set[str] = set()
    for rel in {p["file"] for p in patches}:
        b = backup_path(rel)
        if b.is_file():
            dst = target(rel)
            atomic_write(dst, b.read_text(encoding="utf-8"))
            restored.add(rel)
            print(f"  restored {rel} from {b}")
    # 2) for files without a backup, invert strictly
    for p in patches:
        rel = p["file"]
        if rel in restored:
            print(f"  {p['id']:<28} reverted-from-backup")
            continue
        if p["id"] not in applied:
            print(f"  {p['id']:<28} not-applied")
            continue
        text = read(rel)
        n = text.count(p["replace"])
        if n == 0:
            print(f"  {p['id']:<28} not-applied")
        elif n == 1:
            atomic_write(target(rel), text.replace(p["replace"], p["find"], 1))
            print(f"  {p['id']:<28} reverted")
        else:
            print(f"  {p['id']:<28} AMBIGUOUS ({n} occurrences); left untouched")
    if STATE.exists():
        STATE.unlink()
    print("Done.")
    return OK


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="show changes only; no writes")
    ap.add_argument("--revert", action="store_true", help="restore original bundle from backups")
    args = ap.parse_args()
    if args.check and args.revert:
        ap.error("--check and --revert are mutually exclusive")

    patches = load()
    if args.revert:
        return revert(patches)

    rels = {p["file"] for p in patches}
    texts = {rel: read(rel) for rel in sorted(rels)}
    staged, statuses = preflight(patches, texts)

    print(f"Patches in manifest: {len(patches)}")
    print(f"Mode: {'check' if args.check else 'apply'}\n")
    print_statuses(patches, statuses)

    bad = [sid for sid, st in statuses if st in ("missing", "ambiguous", "both")]
    if bad:
        print("\nNot writing anything (transactional preflight failed).")
        return DRIFT if any(st == "missing" for _, st in statuses) else FAIL

    if args.check:
        print("\nCheck mode: no files were changed.")
        return OK

    # refresh backups when bundle hash changed (Steam updated Crosshair X)
    state = load_state()
    old_hashes = state.get("bundle_hashes", {})
    for rel, text in texts.items():
        b = backup_path(rel)
        if not b.exists() or old_hashes.get(rel) != digest(text):
            atomic_write(b, text)

    # all-or-nothing stage: write only after every patch was staged successfully
    for rel, text in staged.items():
        if text != texts[rel]:
            atomic_write(target(rel), text)

    applied = [pid for pid, st in statuses if st == "pending"] + [
        pid for pid, st in statuses if st == "already"]
    save_state(applied, {rel: digest(text) for rel, text in texts.items()})
    print("\nApplied transactionally; backups + .applied.json updated.")
    return OK


if __name__ == "__main__":
    sys.exit(main())
