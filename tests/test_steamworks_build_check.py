"""Check the post-build API assertion embedded in steamworks_linux.sh.

Only the assertion code is exercised; building the real native addon needs
Rust/node-gyp and the Steamworks SDK and is deliberately not attempted here.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
SCRIPT = SRC / "linux" / "tools" / "steamworks_linux.sh"


def api_js() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    m = re.search(r"API_JS='\n(.*?)\n'\n", text, re.S)
    assert m, "API_JS block not found in steamworks_linux.sh"
    return m.group(1)


def run_api(real: Path):
    return subprocess.run(["node", "-e", api_js(), str(real)], cwd=SRC,
                          capture_output=True, text=True, timeout=20)


def test_missing_export_is_fatal(tmp_path: Path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "index.js").write_text("module.exports = {};\n", encoding="utf-8")
    r = run_api(real)
    assert r.returncode == 1
    assert "API assertion FAILED" in r.stderr


def test_native_load_failure_is_a_clear_warning(tmp_path: Path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "index.js").write_text(
        "module.exports.init = () => ({});\n"
        "module.exports.restartAppIfNecessary = () => false;\n"
        "module.exports.SteamCallback = function SteamCallback() {};\n",
        encoding="utf-8",
    )
    r = run_api(real)
    assert r.returncode == 0, r.stderr
    assert "could not load" in r.stderr and "UNVERIFIED" in r.stderr
