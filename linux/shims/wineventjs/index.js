// wineventjs — Linux implementation for the Crosshair X port.
//
// Replaces the Windows native `wineventjs` module (active window + process
// list). Honest, read-only where possible, no injection / anti-cheat.
//
// API surface consumed by the bundled app:
//   getProcessList()        -> [{ pid, name }]
//   getProcessPath(pid)     -> string (exe path)
//   getIconForExe(exe, size)-> string (icon path; "" if none)
//   isProcessRunning(name)  -> boolean
//   isProcessRunningElevated(name) -> boolean (running as root on Linux)
//   onSystemForeground(cb)  -> cb(processPath, title, handle); polls active window
//   getCurrentSessionId()   -> "linux-session"
//
// Active-window detection uses X11 (_NET_ACTIVE_WINDOW via xdotool/xprop) which
// works under XWayland. If xdotool/xprop are absent, onSystemForeground is
// inert (never blocks, never touches user WM config).

"use strict";

const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

const PROC = "/proc";
const PID_RE = /^\d+$/;
const POLL_MS = 500;

const _xdotool = (() => {
  try { execSync("xdotool --version", { stdio: "ignore", timeout: 1500 }); return true; } catch { return false; }
})();
const _xprop = (() => {
  try { execSync("xprop -version", { stdio: "ignore", timeout: 1500 }); return true; } catch { return false; }
})();

// basename of a process, from /proc/pid/cmdline (argv[0]) with /proc/pid/comm
// fallback. Returns "" when the process is gone or unreadable.
function _procName(pid) {
  const p = String(pid);
  let cmdline = "";
  try { cmdline = fs.readFileSync(path.join(PROC, p, "cmdline"), "utf8"); } catch { return ""; }
  const parts = cmdline.split("\0").filter(Boolean);
  if (parts.length) {
    const base = path.basename(parts[0]);
    if (base) return base;
  }
  try { return fs.readFileSync(path.join(PROC, p, "comm"), "utf8").trim() || ""; } catch { return ""; }
}

// exe path from /proc/pid/exe. Returns "" when unreadable.
function _procPath(pid) {
  try { return fs.readlinkSync(path.join(PROC, String(pid), "exe")); } catch { return ""; }
}

// true if the process is running with effective uid 0 (root) — Linux's
// equivalent of "elevated".
function _isRoot(pid) {
  try {
    const status = fs.readFileSync(path.join(PROC, String(pid), "status"), "utf8");
    const m = status.match(/^Uid:\s+(\d+)/);
    if (m) return Number(m[1]) === 0;
  } catch {}
  return false;
}

function getProcessList() {
  const out = [];
  let entries;
  try { entries = fs.readdirSync(PROC); } catch { return out; }
  for (const e of entries) {
    if (!PID_RE.test(e)) continue;
    const pid = Number(e);
    const name = _procName(pid);
    if (!name) continue;
    out.push({ pid, name });
  }
  return out;
}

function getProcessPath(pid) {
  return _procPath(pid);
}

// No Linux icon database is bundled; honest empty result. The app treats ""
// as "no icon" and continues.
function getIconForExe(exe, size) {
  return "";
}

function _matchProc(name, predicate) {
  const target = String(name).toLowerCase();
  let entries;
  try { entries = fs.readdirSync(PROC); } catch { return false; }
  for (const e of entries) {
    if (!PID_RE.test(e)) continue;
    const n = _procName(Number(e)).toLowerCase();
    if ((n === target || n.indexOf(target) !== -1) && predicate(Number(e))) return true;
  }
  return false;
}

function isProcessRunning(name) {
  return _matchProc(name, () => true);
}

function isProcessRunningElevated(name) {
  return _matchProc(name, _isRoot);
}

function getCurrentSessionId() {
  return "linux-session";
}

// ---- active window (foreground) polling ----

let _foregroundTimer = null;
let _lastPath = "";
let _lastTitle = "";
let _lastHandle = null;

function _run(cmd) {
  try { return execSync(cmd, { encoding: "utf8", timeout: 1500 }).trim(); } catch { return ""; }
}

function _activeWindowInfo() {
  if (!_xdotool) return null;
  const winId = _run("xdotool getactivewindow");
  if (!winId) return null;
  let pidNum = 0;
  if (_xprop) {
    const m = _run(`xprop -id ${winId} _NET_WM_PID`).match(/(\d+)/);
    if (m) pidNum = Number(m[1]);
  }
  const exePath = pidNum ? _procPath(pidNum) : "";
  let title = "";
  try { title = _run(`xdotool getwindowname ${winId}`); } catch {}
  return { path: exePath, title, handle: winId };
}

function _pollForeground(cb) {
  const info = _activeWindowInfo();
  if (!info) return;
  const changed = info.path !== _lastPath || info.title !== _lastTitle || info.handle !== _lastHandle;
  if (!changed) return;
  _lastPath = info.path;
  _lastTitle = info.title;
  _lastHandle = info.handle;
  try { cb(info.path, info.title, String(info.handle)); } catch {}
}

function onSystemForeground(cb) {
  if (_foregroundTimer) {
    clearInterval(_foregroundTimer);
    _foregroundTimer = null;
  }
  _foregroundTimer = setInterval(() => _pollForeground(cb), POLL_MS);
  if (_foregroundTimer.unref) _foregroundTimer.unref();
  // fire once immediately so the app gets a current reading
  _pollForeground(cb);
  return { remove: () => { if (_foregroundTimer) { clearInterval(_foregroundTimer); _foregroundTimer = null; } } };
}

module.exports = {
  getProcessList,
  getProcessPath,
  getIconForExe,
  isProcessRunning,
  isProcessRunningElevated,
  onSystemForeground,
  getCurrentSessionId,
  // introspection (read-only, honest)
  __honest: {
    scope: "Linux /proc + xdotool/xprop (X11/XWayland); no game injection, no anti-cheat, no WM config changes",
  },
};
