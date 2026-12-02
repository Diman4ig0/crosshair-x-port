"""install.sh staging/swap test with a tiny fake asar and stub npm/patches.

This exercises the real install.sh logic without the 468 MB application or npm.
No real Steam files, Steam configs or app/ contents are touched.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent

ASAR_PAYLOAD = {
    "out/main/index.js": b"MAIN",
    "config/env.json": b"{}",
    "community-backup/presets.json": b"[]",
}


def make_asar(path: Path) -> None:
    header: dict = {"files": {}}
    data = b""
    for name, payload in ASAR_PAYLOAD.items():
        parts = name.split("/")
        node = header
        for part in parts[:-1]:
            child = node["files"].get(part)
            if child is None:
                child = {"files": {}}
                node["files"][part] = child
            node = child
        node["files"][parts[-1]] = {"offset": str(len(data)), "size": str(len(payload))}
        data += payload
    js = json.dumps(header, separators=(",", ":")).encode("utf-8")
    aligned = js + b"\x00" * ((-len(js)) % 4)
    payload = struct.pack("<I", len(js)) + aligned
    header_buf = struct.pack("<I", len(payload)) + payload
    path.write_bytes(struct.pack("<II", 4, len(header_buf)) + header_buf + data)


def project(tmp: Path) -> tuple[Path, Path, dict[str, str]]:
    root = tmp / "repo"
    for rel in ("install.sh", "docs/tools/asar_ls.py", "linux/tools/ico2png.py"):
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SRC / rel, dst)
    patches = root / "patches"
    patches.mkdir(parents=True, exist_ok=True)
    # The real patch engine is tested separately; here we only need a hook that
    # can succeed or fail so install.sh's rollback path is exercised.
    (patches / "apply.py").write_text(
        "import os, pathlib, sys\n"
        "if os.environ.get('TEST_PATCH_FAIL') == '1':\n"
        "    sys.exit('stub patch failure')\n"
        "root = pathlib.Path(__file__).resolve().parent.parent\n"
        "f = root / 'app/out/main/index.js'\n"
        "f.write_text(f.read_text() + ' PATCHED')\n"
        "print('stub patches applied')\n",
        encoding="utf-8",
    )
    game = tmp / "game"
    (game / "resources").mkdir(parents=True)
    (game / "resources/some.txt").write_text("resource", encoding="utf-8")
    make_asar(game / "app.asar")
    bindir = tmp / "bin"
    bindir.mkdir()
    npm = bindir / "npm"
    npm.write_text(
        "#!/bin/sh\nmkdir -p node_modules/electron/dist\n"
        ": > node_modules/electron/dist/electron\n"
        "chmod +x node_modules/electron/dist/electron\n",
        encoding="utf-8",
    )
    npm.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"
    env.pop("TEST_PATCH_FAIL", None)
    return root, game / "app.asar", env


def run(root: Path, asar: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(root / "install.sh"), str(asar)], cwd=root,
                          env=env, capture_output=True, text=True, timeout=60)


def test_staging_keeps_previous_app_on_extraction_failure(tmp_path: Path):
    root, asar, env = project(tmp_path)
    r = run(root, asar, env)
    assert r.returncode == 0, (r.stdout, r.stderr)
    app = root / "app"
    assert (app / "out/main/index.js").read_text() == "MAIN PATCHED"
    assert (app / "config/env.json").is_file()
    assert (app / "community-backup/presets.json").is_file()
    assert (app / "resources/some.txt").is_file()
    assert not list(root.glob("app.old-*")), "fresh install should not create a rollback"

    # Simulate a working installed app, then make extraction fail under install.sh.
    (app / "out/main/index.js").write_text("OLD-WORKING")
    (app / "MARKER").write_text("user data", encoding="utf-8")
    asar.write_bytes(b"not an asar at all")
    r2 = run(root, asar, env)
    assert r2.returncode != 0
    assert (app / "out/main/index.js").read_text() == "OLD-WORKING"
    assert (app / "MARKER").read_text() == "user data"
    assert not (root / "app.build.new").exists(), "staging dir must be cleaned up"


def test_patch_failure_restores_previous_app(tmp_path: Path):
    root, asar, env = project(tmp_path)
    assert run(root, asar, env).returncode == 0
    app = root / "app"
    (app / "out/main/index.js").write_text("OLD-WORKING")
    (app / "MARKER").write_text("user data", encoding="utf-8")
    env["TEST_PATCH_FAIL"] = "1"
    r = run(root, asar, env)
    assert r.returncode != 0
    assert (app / "MARKER").read_text() == "user data"
    assert (app / "out/main/index.js").read_text() == "OLD-WORKING"
    # The old build is restored in place; no stale rollback dir is left behind.
    assert not list(root.glob("app.old-*"))
    assert not (root / "app.build.new").exists()

    env.pop("TEST_PATCH_FAIL")
    r2 = run(root, asar, env)
    assert r2.returncode == 0, (r2.stdout, r2.stderr)
    assert (app / "out/main/index.js").read_text() == "MAIN PATCHED"
    rollbacks = list(root.glob("app.old-*"))
    assert len(rollbacks) == 1, "successful reinstall keeps one rollback"
    assert (rollbacks[0] / "MARKER").is_file()
