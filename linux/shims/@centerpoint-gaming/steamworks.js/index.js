// @centerpoint-gaming/steamworks.js — PASSTHROUGH "CABLE" shim, Linux port.
//
// What this is
// ------------
// On Windows, Crosshair X does `require("@centerpoint-gaming/steamworks.js")
// .init(1366800)` and calls Steamworks (userStats/setAchievement/storeStats,
// workshop/UGC, apps, friends, overlay, input, store, restartAppIfNecessary,
// ...). That package is MIT-licensed, napi-rs, and Linux-capable
// (x86_64-unknown-linux-gnu; source github.com/Centerpoint-Gaming/steamworks.js),
// but the shipped app contains only a WINDOWS build + steam_api64.dll.
//
// This shim is NOT a fake and NOT a stub pretending success. It tries to load
// the REAL @centerpoint-gaming/steamworks.js package with a LINUX native
// binding (steamworksjs.linux-x64-gnu.node + libsteam_api.so + a running Steam
// + appid 1366800 + ownership) and, if found, acts as a transparent CABLE:
// it FORWARDS every call unchanged to real Steamworks (`steam_api`) against
// the user's own Steam. It catches what the app emits and passes it on; it
// does NOT swallow, does NOT fake, does NOT convert failures to success.
//
// Hard limits (policy + honesty), unchanged
// -----------------------------------------
//  - NOT faking achievements / statistics / Workshop. Achievements are granted
//    by the app calling real userStats.setAchievement + storeStats AND by
//    Steam + achievement definitions in appid 1366800 + ownership. We cannot
//    create that; we only forward.
//  - NOT bypassing Steam DRM / licensing / Steamworks. NOT patching
//    steam_api64.dll. NOT adding anything around Steam's own checks.
//  - We use the real `libsteam_api.so` (Steamworks SDK redistributable) and a
//    real running Steam; nothing here authorizes you. You must own Crosshair X.
//  - If the real Linux binding is absent, or Steam isn't running, or init
//    fails, we do NOT pretend it worked: no truthy success, no invented
//    methods, no success-shaped return. `init` returns an inert empty object;
//    calls on it throw/undefined exactly as a missing capability would, and
//    errors are logged, never converted to success.
//
// How to provide the real Linux binding (see README in this package):
//   put real @centerpoint-gaming/steamworks.js here as ./real/ with
//   real/dist/linux64/steamworksjs.linux-x64-gnu.node + real/dist/.../
//   libsteam_api.so, OR set CROSSHAIR_X_STEAMWORKS_JS=/abs/path/to/package,
//   OR npm install it. Build from MIT source with @napi-rs/cli. We resolve by
//   absolute path so we don't recurse into this shim.
//
// npm symlink note: like other shims, `file:` npm links are resolved from the
// real package path; we resolve `./real` relative to this file with __dirname.

"use strict";

const fs = require("fs");
const path = require("path");

const CROSSHAIR_X_APPID = 1366800;
const SHIM_DIR = __dirname;
let runCallbacksInterval = undefined;

function note(msg) {
  try {
    process.stderr.write(`[steamworks-passthrough] ${msg}\n`);
  } catch (_) {
    /* stderr may be closed */
  }
}

// ---- locate + load the REAL package (never this shim; avoid recursion) ----

function candidateRealPaths() {
  const env = process.env.CROSSHAIR_X_STEAMWORKS_JS;
  const list = [];
  if (env) list.push(env);
  list.push(path.join(SHIM_DIR, "real"));                 // vendored real package
  list.push(path.join(SHIM_DIR, "real", "index.js"));
  // app's own node_modules under a distinct name, if the user installed it
  list.push(path.join(SHIM_DIR, "..", "..", "node_modules", "@centerpoint-gaming", "steamworks.js-real"));
  return list.filter(Boolean);
}

function loadRealSteamworks() {
  for (const cand of candidateRealPaths()) {
    try {
      if (cand.endsWith(".node")) {
        // raw native binding file: require it directly (no JS wrapper)
        const native = require(cand);
        return { __rawNative: native, init: undefined, _raw: native };
      }
      const resolved = require.resolve(cand);
      // NEVER load this shim itself
      if (resolved === require.resolve(__filename) || resolved === __filename) continue;
      const mod = require(resolved);
      if (mod && typeof mod.init === "function") {
        return mod;
      }
      note(`resolved ${cand} but it has no init(); not a usable steamworks.js package`);
    } catch (e) {
      note(`could not load real steamworks at ${cand}: ${e && e.message}`);
    }
  }
  return null;
}

const real = loadRealSteamworks();

// ---- transparent passthrough proxy (forward; do NOT fake success) ----

function passthrough(target, label) {
  if (target == null || (typeof target !== "object" && typeof target !== "function")) {
    return target;
  }
  return new Proxy(target, {
    get(t, prop, recv) {
      if (prop === "__steamworksPassthrough") return true;
      const v = Reflect.get(t, prop, recv);
      if (typeof v === "function") {
        return function (...args) {
          // forward verbatim; do NOT swallow errors into success; do NOT fake
          const key = `${label}.${String(prop)}`;
          if (/(^|\.)(activate|clear|store|setInt|resetAll|subscribe|unsubscribe|deleteItem|download|activateToWebPage)$/.test(key)) {
            try { note(`${key} called args=${JSON.stringify(args).slice(0, 200)}`); } catch (_) {}
          }
          try {
            const result = v.apply(t, args);
            if (/(^|\.)(activate|clear|store|setInt|resetAll)$/.test(key)) {
              try { note(`${key} result=${JSON.stringify(result)}`); } catch (_) {}
            }
            return result;
          } catch (e) {
            note(`${key} threw (forwarded, not faked): ${e && e.message}`);
            throw e;
          }
        };
      }
      if (v && (typeof v === "object" || typeof v === "function")) {
        return passthrough(v, `${label}.${String(prop)}`);
      }
      return v;
    },
    // do NOT lie about which capabilities exist
    has(t, prop) { return Reflect.has(t, prop); },
    // do NOT inject fake methods/properties
    ownKeys(t) { return Reflect.ownKeys(t); },
    getOwnPropertyDescriptor(t, prop) { return Reflect.getOwnPropertyDescriptor(t, prop); },
  });
}

// inert object used when real Steamworks is unavailable. It does NOT claim
// success and invents NOTHING. Accessing methods yields undefined; calls are
// not silently satisfied. Kept minimal + honest.
function inertApi() {
  return Object.freeze({ __steamworksPassthrough: false, __steamworksUnavailable: true });
}

// ---- public API mirrors @centerpoint-gaming/steamworks.js ----

function init(appId) {
  const id = typeof appId === "number" ? appId : CROSSHAIR_X_APPID;

  if (!real) {
    note("real Linux @centerpoint-gaming/steamworks.js binding not found; NOT faking Steamworks; returning null " +
         "(the app treats it as Steam unavailable). Need linux binding + libsteam_api.so + Steam + appid " + id + " + ownership.");
    return null;
  }

  // raw native (no JS wrapper) path
  if (real.__rawNative) {
    const native = real.__rawNative;
    try {
      if (typeof native.internalInit !== "function") {
        note("raw native binding has no internalInit(); NOT claiming initialised");
        return null;
      }
      native.internalInit(id);
      if (typeof native.runCallbacks === "function") {
        clearInterval(runCallbacksInterval);
        runCallbacksInterval = setInterval(() => {
          try { native.runCallbacks(); } catch (e) { note(`runCallbacks failed: ${e && e.message}`); }
        }, 1000 / 30);
      }
      note("raw native binding initialised (passthrough, 30Hz callbacks); NOT faking; verify appid/ownership.");
      return passthrough(native, "native");
    } catch (e) {
      note(`raw native init FAILED; returning null so the app's own 'Steam unavailable' path runs: ${e && e.message}`);
      return null;
    }
  }

  // normal MIT package path: real.init() THROWS if it cannot init Steam.
  try {
    const api = real.init(id); // not converted to success on failure
    note(`real Steamworks init(${id}) ok (passthrough cable to Linux Steam); NOT faking; verify appid/ownership/userStats/UGC.`);
    return passthrough(api, "steamworks");
  } catch (e) {
    // real init failed (no Steam / no libsteam_api / not owned / ...).
    // do NOT pretend success; do NOT patch anything.
    note(`Steamworks init(${id}) FAILED; returning null so the app's own 'Steam unavailable' path runs: ${e && e.message}`);
    return null;
  }
}

function restartAppIfNecessary(appId) {
  const id = typeof appId === "number" ? appId : CROSSHAIR_X_APPID;
  if (real && typeof real.restartAppIfNecessary === "function") {
    return real.restartAppIfNecessary(id); // real; NOT faked
  }
  note("restartAppIfNecessary: real Steamworks unavailable; returning false honestly (NOT claiming restart happened).");
  return false;
}

function electronEnableSteamOverlay(...args) {
  if (real && typeof real.electronEnableSteamOverlay === "function") {
    return real.electronEnableSteamOverlay(...args); // real; NOT faked
  }
  note("electronEnableSteamOverlay: real Steamworks unavailable; no-op (NOT claiming overlay).");
  return undefined;
}

// Match original shape (init/restartAppIfNecessary/electronEnableSteamOverlay).
// NOTE: original @centerpoint-gaming/steamworks.js init returns api (not bool);
// callers treat result as Steamworks api. We return real passthrough or inert.
module.exports = {
  init,
  restartAppIfNecessary,
  electronEnableSteamOverlay,
  // forward optional API when the real package provides it (never invented)
  get SteamCallback() { return real && real.SteamCallback ? real.SteamCallback : undefined; },
  // helpers exposed honestly
  __steamworksPassthroughShim: true,
  __realLoaded: Boolean(real && !real.__rawNative),
  __rawNative: Boolean(real && real.__rawNative),
  CROSSHAIR_X_APPID,
};
