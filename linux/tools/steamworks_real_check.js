#!/usr/bin/env node
"use strict";
// READ-ONLY real Steamworks check for the Crosshair X Linux port.
// NOT faking, NOT a DRM/licensing bypass, NO writes.
//
// Verifies, with honest output, that the passthrough shim + REAL Linux
// @centerpoint-gaming/steamworks.js binding + libsteam_api.so + running logged-in
// Steam + appid 1366800 + ownership actually initialise AND expose read-only
// data. It NEVER calls setAchievement / activate / store / setInt / resetAll /
// clear / subscribe / unsubscribe / download / createItem / updateItem /
// deleteItem / any Workshop write, and never writes to Steam. Read-only calls
// only. `process.exit` is forced so shim runCallbacks@30Hz cannot keep the
// process alive. Exit code 0 only if read-only checks pass; otherwise 1.
//
// Requires (read-only):
//   SteamAppId=1366800 SteamGameId=1366800
//   CROSSHAIR_X_STEAMWORKS_JS=/abs/path/to/real-package   (or shim real/)
//   LD_LIBRARY_PATH=<dir with libsteam_api.so>
//   + running logged-in Steam + appid 1366800 + ownership
// Use steam-launch.sh which sets SteamAppId + wires real + LD_LIBRARY_PATH.
//
// app-level END-TO-END (setAchievement+store -> real Steam achievement;
// Workshop-write; stats-write) is NOT checked here and NOT verified by this
// port; writing would require explicit consent and cannot be undone.

const path = require("path");

const SHIM =
  process.argv[2] ||
  path.join(__dirname, "..", "shims", "@centerpoint-gaming", "steamworks.js");
const APPID = 1366800;
const OUT = [];
function log(k, v) { OUT.push([k, v]); }

function finish(ok) {
  for (const [k, v] of OUT) process.stdout.write(`${k}: ${v}\n`);
  process.stdout.write(`READONLY_OK: ${ok ? "true" : "false"}\n`);
  process.stdout.write(
    "NOTE: app-level WRITE (setAchievement+store, stats-write, Workshop-write) NOT verified; nothing faked; no DRM/licensing bypass.\n"
  );
  process.exit(ok ? 0 : 1);
}

let sw;
try {
  sw = require(SHIM);
} catch (e) {
  log("error", "require shim failed: " + (e && e.message));
  finish(false);
}

let api;
try {
  api = sw.init(APPID);
} catch (e) {
  log("error", "init threw: " + (e && e.message));
  finish(false);
}

try {
  const realLoaded = sw.__realLoaded === true;
  log("realLoaded", realLoaded);
  log("appid", api.utils && api.utils.getAppId ? api.utils.getAppId() : "n/a");

  const apps = api.apps || {};
  const subscribed = apps.isSubscribedApp ? apps.isSubscribedApp(APPID) : null;
  const installed = apps.isAppInstalled ? apps.isAppInstalled(APPID) : null;
  const dir = apps.appInstallDir ? apps.appInstallDir(APPID) : null;
  log("apps.isSubscribedApp(1366800)", subscribed);
  log("apps.isAppInstalled(1366800)", installed);
  log("apps.appInstallDir", dir);

  // achievements READ-ONLY
  const ach = api.achievement || {};
  let names = [];
  try { names = ach.names ? ach.names() : []; } catch { names = []; }
  log("achievement.names.length", Array.isArray(names) ? names.length : "n/a");
  if (names.length && ach.isActivated) {
    try { log("achievement.isActivated(" + names[0] + ")", ach.isActivated(names[0])); } catch { log("achievement.isActivated", "threw(forwarded,not-faked)"); }
  }

  // stats READ-ONLY (getInt only; NO setInt/store/resetAll)
  const stats = api.stats || {};
  log("stats.getInt present", typeof stats.getInt === "function");
  if (typeof stats.getInt === "function") {
    try { log("stats.getInt(NUM_CROSSHAIRS_APPLIED)", stats.getInt("NUM_CROSSHAIRS_APPLIED")); } catch { log("stats.getInt", "threw(forwarded,not-faked)"); }
  }

  // workshop READ-ONLY (list keys; getSubscribedItems read-only; NO writes)
  const ws = api.workshop || {};
  log("workshop keys", Object.keys(ws).join(","));
  if (typeof ws.getSubscribedItems === "function") {
    try { const s = ws.getSubscribedItems(); log("workshop.getSubscribedItems.count", Array.isArray(s) ? s.length : "n/a"); } catch { log("workshop.getSubscribedItems", "threw(forwarded,not-faked)"); }
  }

  const ok =
    realLoaded &&
    subscribed === true &&
    installed === true &&
    (api.utils && api.utils.getAppId ? api.utils.getAppId() === APPID : false);
  finish(ok);
} catch (e) {
  log("error", "read-only checks threw (forwarded, not faked): " + (e && e.message));
  finish(false);
}
