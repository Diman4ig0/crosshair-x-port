#!/usr/bin/env node
"use strict";
// Steamworks Linux binding introspector (READ-ONLY; no DRM/licensing/faking).
// Loads a raw steamworksjs.*.node OR the real steamworks.js package and prints
// the actual exported keys + namespace functions, comparing against the exact
// API Crosshair X calls (extracted from app/out/main/index*.js). No init() is
// attempted here; run the separate real-Steam check for that. No writes.

const fs = require("fs");
const path = require("path");

const REQUIRED = {
  apps: ["isSubscribedApp", "isAppInstalled", "appInstallDir"],
  achievement: ["activate", "isActivated", "clear", "names"],
  stats: ["getInt", "setInt", "store", "resetAll"],
  workshop: ["subscribe", "unsubscribe", "state", "installInfo", "downloadInfo",
             "download", "getItems", "getAllItems", "getUserItems", "deleteItem"],
  overlay: ["activateToWebPage"],
};

const target = process.argv[2];
if (!target) {
  console.error("usage: node steamworks_introspect.js <path-to-.node OR steamworks.js package OR real package dir>");
  process.exit(2);
}

let obj = null;
const note = [];
try {
  obj = require(target);
} catch (e) {
  console.error("require failed:", e.message);
  console.error("hint: put libsteam_api.so next to the .node and set LD_LIBRARY_PATH");
  process.exit(1);
}

// raw native vs JS wrapper
const native = obj && obj.__rawNative ? obj.__rawNative : obj;
const keys = Object.keys(native);
console.log("target:", target);
console.log("top-level keys:", JSON.stringify(keys, null, 2));

let missingTotal = 0;
for (const [ns, fns] of Object.entries(REQUIRED)) {
  const actual = native[ns] ? Object.keys(native[ns]) : null;
  console.log(`\nnamespace ${ns}:`, actual ? JSON.stringify(actual) : "MISSING");
  if (!native[ns]) { missingTotal += fns.length; note.push(`missing namespace ${ns}`); continue; }
  for (const fn of fns) {
    const has = typeof native[ns][fn] === "function";
    if (!has) { missingTotal += 1; note.push(`${ns}.${fn}`); }
  }
}

// The real steamworks.js package wraps a `callback` + `internalInit` + `runCallbacks`.
for (const k of ["internalInit", "runCallbacks", "restartAppIfNecessary", "init"]) {
  if (typeof native[k] !== "function") note.push(`top-level ${k}`);
}
if (native.callback) console.log("\ncallback keys:", JSON.stringify(Object.keys(native.callback)));

console.log("\n--- comparison vs Crosshair X required API ---");
console.log(missingTotal === 0 && note.filter((n) => !n.startsWith("top-level")).length === 0
  ? "OK: all required namespace functions present"
  : `MISSING (${note.length}): ${note.join(", ")}`);
console.log("NOTE: presence != Steamworks working; still needs running Steam + appid 1366800 + ownership + real init + achievement definitions + NO faking.");
