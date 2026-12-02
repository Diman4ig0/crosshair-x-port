"""Real Steamworks integration test (SKIPPED unless explicitly enabled).

Runs only when CX_TEST_STEAMWORKS=1 + a built Linux binding +
CROSSHAIR_X_STEAMWORKS_JS=<real steamworks.js> + libsteam_api.so +
a logged-in Steam session + appid 1366800 + ownership. READ-ONLY; may call
reads (isActivated/getInt/getSubscribedItems); never calls
setAchievement/activate/store/setInt/resetAll/clear/workshop writes. No DRM,
no faking.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
SHIM = SRC / "linux/shims/@centerpoint-gaming/steamworks.js/index.js"

ENABLED = (
    os.environ.get("CX_TEST_STEAMWORKS") == "1"
    and os.environ.get("CROSSHAIR_X_STEAMWORKS_JS")
    and os.environ.get("LD_LIBRARY_PATH")
)

REQUIRED = {
    "apps": ["isSubscribedApp", "isAppInstalled", "appInstallDir"],
    "achievement": ["activate", "isActivated", "clear", "names"],
    "stats": ["getInt", "setInt", "store", "resetAll"],
}


def test_real_steamworks_readonly():
    if not ENABLED:
        import pytest
        pytest.skip("set CX_TEST_STEAMWORKS=1 + CROSSHAIR_X_STEAMWORKS_JS + LD_LIBRARY_PATH + Steam session")
    code = f"""
const s=require({json.dumps(str(SHIM))});
const api=s.init(1366800);
if(!api){{console.error('null api');process.exit(1);}}
const names = (api.achievement && api.achievement.names) ? api.achievement.names() : [];
const ws = api.workshop || {{}};
let subscribedItems = null;
try {{ subscribedItems = typeof ws.getSubscribedItems==='function' ? ws.getSubscribedItems() : null; }} catch(_) {{ subscribedItems = null; }}
const out={{
  realLoaded:s.__realLoaded,
  subscribed:api.apps.isSubscribedApp(1366800),
  installed:api.apps.isAppInstalled(1366800),
  appInstallDir: api.apps.appInstallDir ? api.apps.appInstallDir(1366800) : null,
  appid: api.utils && api.utils.getAppId ? api.utils.getAppId() : null,
  names: names.length,
  // READ-ONLY only; never writes. isActivated/getInt are reads.
  isActivatedReadOnly: (names.length && api.achievement.isActivated) ? api.achievement.isActivated(names[0]) : null,
  statsGetIntReadOnly: (api.stats && typeof api.stats.getInt==='function') ? api.stats.getInt('NUM_CROSSHAIRS_APPLIED') : null,
  workshopSubscribedCountReadOnly: Array.isArray(subscribedItems) ? subscribedItems.length : null,
  workshopHasWriteFns: ['subscribe','unsubscribe','download','createItem','updateItem','updateItemWithCallback','deleteItem'].every(k=>typeof ws[k]==='function'),
}};
process.stdout.write(JSON.stringify(out));process.exit(0);
"""
    env = os.environ.copy()
    env.setdefault("SteamAppId", "1366800")
    env.setdefault("SteamGameId", "1366800")
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["realLoaded"] is True
    assert data["subscribed"] is True
    assert data["installed"] is True
    assert data["appid"] == 1366800
    assert data["names"] >= 0
    assert isinstance(data["appInstallDir"], str) and data["appInstallDir"]
    assert data["workshopHasWriteFns"] is True  # exposed; NOT called; write NOT verified
    # read-only reads return without error; do not assert user-specific truth values
    assert data["isActivatedReadOnly"] in (True, False, None)
    assert data["statsGetIntReadOnly"] is None or isinstance(data["statsGetIntReadOnly"], (int, float))
    assert data["workshopSubscribedCountReadOnly"] is None or isinstance(data["workshopSubscribedCountReadOnly"], int)
