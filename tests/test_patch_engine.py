"""Tests for the transactional patch engine (patches/apply.py).

Each test builds an isolated temp project with the real apply.py + a small
patches.json, then invokes it as a subprocess (same way install.sh does).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
APPLY = SRC / "patches" / "apply.py"


def project(tmp: Path, bundle: str, patches: list[dict] | None = None) -> Path:
    root = tmp / "proj"
    (root / "patches").mkdir(parents=True)
    (root / "app" / "out" / "main").mkdir(parents=True)
    shutil.copy2(APPLY, root / "patches" / "apply.py")
    (root / "app" / "out" / "main" / "index.js").write_text(bundle, encoding="utf-8")
    if patches is None:
        patches = [
            {"id": "p1", "file": "app/out/main/index.js", "find": "AAA", "replace": "BBB",
             "reason": "test", "status": "WORKS"},
            {"id": "p2", "file": "app/out/main/index.js", "find": "CCC", "replace": "DDD",
             "reason": "test", "status": "WORKS"},
        ]
    (root / "patches" / "patches.json").write_text(json.dumps({"patches": patches}), encoding="utf-8")
    return root


def run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(root / "patches" / "apply.py"), *args],
                          cwd=root, capture_output=True, text=True)


def bundle_text(root: Path) -> str:
    return (root / "app" / "out" / "main" / "index.js").read_text(encoding="utf-8")


def test_apply_all_and_state(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA CCC")
    r = run(root)
    assert r.returncode == 0, r.stderr
    assert bundle_text(root) == "BBB DDD"
    state = json.loads((root / "patches" / ".applied.json").read_text())
    assert state["applied"] == ["p1", "p2"]
    assert "bundle_hashes" in state


def test_drift_writes_nothing(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA XXX")  # second anchor missing
    before = bundle_text(root)
    r = run(root)
    assert r.returncode == 2, r.stderr
    assert bundle_text(root) == before, "partial application"
    assert not (root / "patches" / ".applied.json").exists()


def test_ambiguous_writes_nothing(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA AAA CCC")
    before = bundle_text(root)
    r = run(root)
    assert r.returncode == 1, r.stderr
    assert bundle_text(root) == before


def test_both_old_and_new_refused(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA BBB CCC")
    before = bundle_text(root)
    r = run(root)
    assert r.returncode == 1
    assert bundle_text(root) == before


def test_idempotent_second_run(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA CCC")
    assert run(root).returncode == 0
    first = bundle_text(root)
    r = run(root)
    assert r.returncode == 0, r.stderr
    assert bundle_text(root) == first
    assert "already applied" in r.stdout


def test_revert_restores_original(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA CCC")
    assert run(root).returncode == 0
    r = run(root, "--revert")
    assert r.returncode == 0, r.stderr
    assert bundle_text(root) == "AAA CCC"
    assert not (root / "patches" / ".applied.json").exists()


def test_check_does_not_write(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA CCC")
    before = bundle_text(root)
    r = run(root, "--check")
    assert r.returncode == 0, r.stderr
    assert bundle_text(root) == before
    assert not (root / "patches" / ".applied.json").exists()


def test_check_and_revert_rejected(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA CCC")
    assert run(root).returncode == 0
    r = run(root, "--check", "--revert")
    assert r.returncode != 0
    assert bundle_text(root) == "BBB DDD"


def test_path_escape_rejected(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA CCC")
    sibling = tmp_path / "proj-evil"
    (sibling / "app" / "out" / "main").mkdir(parents=True)
    (sibling / "app" / "out" / "main" / "index.js").write_text("AAA CCC")
    evil = [{"id": "evil", "file": "../proj-evil/app/out/main/index.js",
             "find": "AAA", "replace": "ZZZ", "reason": "x", "status": "WORKS"}]
    (root / "patches" / "patches.json").write_text(json.dumps({"patches": evil}))
    r = run(root)
    assert r.returncode != 0
    assert (sibling / "app" / "out" / "main" / "index.js").read_text() == "AAA CCC"


def test_stale_backup_refreshed_on_bundle_change(tmp_path: Path) -> None:
    root = project(tmp_path, "AAA CCC")
    assert run(root).returncode == 0
    # Steam update: fresh bundle with the same anchors
    (root / "app" / "out" / "main" / "index.js").write_text("AAA CCC NEW")
    assert run(root).returncode == 0
    backup = (root / "patches" / "backup" / "app" / "out" / "main" / "index.js")
    assert backup.read_text() == "AAA CCC NEW"
    assert run(root, "--revert").returncode == 0
    assert bundle_text(root) == "AAA CCC NEW"


def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    p = {"id": "dup", "file": "app/out/main/index.js", "find": "AAA", "replace": "BBB",
         "reason": "x", "status": "WORKS"}
    root = project(tmp_path, "AAA", [p, dict(p)])
    r = run(root)
    assert r.returncode != 0
    assert bundle_text(root) == "AAA"
