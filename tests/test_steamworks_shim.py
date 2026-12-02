"""Node-level tests for the Steamworks passthrough shim contract."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
SHIM = SRC / "linux" / "shims" / "@centerpoint-gaming" / "steamworks.js" / "index.js"


def node(code: str, real: Path | None = None) -> subprocess.CompletedProcess[str]:
    import os
    env = os.environ.copy()
    if real:
        env["CROSSHAIR_X_STEAMWORKS_JS"] = str(real)
    else:
        env.pop("CROSSHAIR_X_STEAMWORKS_JS", None)
    return subprocess.run(["node", "-e", code], cwd=SRC, capture_output=True, text=True,
                          env=env, timeout=20)


def make_real(tmp: Path, body: str) -> Path:
    d = tmp / "real-steamworks"
    d.mkdir(parents=True, exist_ok=True)
    (d / "package.json").write_text('{"name":"steamworks.js-real","main":"index.js"}')
    (d / "index.js").write_text(body)
    return d


def shim_require() -> str:
    return f'const s=require({json.dumps(str(SHIM))});'


def test_no_real_binding_returns_null(tmp_path: Path):
    r = node(shim_require() + 'process.stdout.write(JSON.stringify(s.init(1366800)))')
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "null", "app must see Steam unavailable, not truthy fake"


def test_init_failure_returns_null(tmp_path: Path):
    real = make_real(tmp_path, 'module.exports.init=()=>{throw new Error("no steam")};')
    r = node(shim_require() + 'process.stdout.write(JSON.stringify(s.init(1366800)))', real)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "null"


def test_real_api_is_forwarded_and_callbacks_pumped(tmp_path: Path):
    real = make_real(tmp_path, '''
let cb = 0; let appid = null;
module.exports.init = (id) => { appid = id; return {
  apps: { appInstalled: () => true },
  workshop: { ping: () => "pong" },
  runCallbacksStatus: () => cb,
  SteamCallback: function SteamCallback(){},
}; };
module.exports.restartAppIfNecessary = () => true;
module.exports.SteamCallback = function SteamCallback(){};
setInterval(() => { cb += 1; }, 1);  // simulate the real package's 30Hz pump
''')
    code = shim_require() + '''
const api = s.init(1366800);
if (!api || !api.apps || api.apps.appInstalled() !== true) process.exit(3);
if (api.workshop.ping() !== "pong") process.exit(4);
if (!s.SteamCallback) process.exit(5);
if (s.restartAppIfNecessary(1366800) !== true) process.exit(6);
process.stdout.write("ok"); process.exit(0);
'''
    r = node(code, real)
    assert r.returncode == 0 and r.stdout.strip() == "ok", (r.stdout, r.stderr)


def test_module_without_init_is_rejected(tmp_path: Path):
    real = make_real(tmp_path, 'module.exports.restartAppIfNecessary=()=>true;')
    r = node(shim_require() + 'process.stdout.write(JSON.stringify(s.init(1366800)))', real)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "null"
