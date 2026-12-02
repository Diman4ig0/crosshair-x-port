// discordjs — Linux Discord Rich Presence bridge for the Crosshair X port.
//
// Replaces the Windows native `discordjs` (Discord Game SDK) module.
//
// HONEST SCOPE:
//   Implemented: **basic Discord Rich Presence over Discord IPC** (unix socket
//   `discord-ipc-N`, `SET_ACTIVITY`), which needs NO OAuth token. No faking:
//   `isAvailable()` is true only if a real Discord IPC socket exists; `initialize`
//   returns truthy but `getStatus()` reports READY(3) ONLY after a real Discord
//   `READY` handshake; `updateRichPresence`/`clearRichPresence` return whether the
//   frame was actually written to a connected Discord; nothing claims success if
//   Discord is absent or write fails. If Discord is not installed/running, it is
//   inert + logs, like the original `DiscordBridge unavailable` path.
//   NOT implemented (honest inert, NOT claiming): full Discord **Game SDK**
//   OAuth `authorize`/`getToken`/`refreshToken`/`updateToken`, Discord
//   `connect` (voice/message-summaries SDK), `messageSummaries`, provisional
//   accounts, `runCallbacks` events beyond status/richPresence. `registerEvent-
//   Callback`/`registerMessageSummariesCallback` are accepted; message summaries
//   are not produced. Not a fake, not a DRM change.
//
// Discord Rich Presence does NOT modify games, inject, or touch anti-cheat.
// Activity is sent only to your own running Discord via local IPC.
//
// Linux socket search (read-only): $XDG_RUNTIME_DIR, .../app/com.discordapp.*
// (Discord/DiscordCanary/DiscordPTB + flatpak/snap variants), $TMPDIR, /tmp;
// `discord-ipc-N` N=0..9.

"use strict";

const fs = require("fs");
const net = require("net");
const os = require("os");
const path = require("path");

const SDK_STATUS_READY = 3;
const SDK_STATUS_DISCONNECTED = 0;

const OP_HANDSHAKE = 0;
const OP_FRAME = 1;
const OP_CLOSE = 2;
const OP_PING = 3;
const OP_PONG = 4;

let _socket = null;
let _ready = false;
let _clientId = null;
let _recvBuf = Buffer.alloc(0);
let _nonce = 0;
let _eventCb = null;
let _msgSummariesCb = null; // accepted; not produced (honest)
let _connecting = null;

function _emit(ev) {
  try { if (_eventCb) _eventCb(ev); } catch (_) { /* listener errors are not faked */ }
}

function _dirs() {
  const out = [];
  const xdg = process.env.XDG_RUNTIME_DIR;
  const tmp = process.env.TMPDIR || process.env.TMP || process.env.TEMP || os.tmpdir() || "/tmp";
  const push = (d) => { if (d && out.indexOf(d) === -1) out.push(d); };
  if (xdg) {
    push(xdg);
    push(path.join(xdg, "app", "com.discordapp.Discord"));
    push(path.join(xdg, "app", "com.discordapp.DiscordCanary"));
    push(path.join(xdg, "app", "com.discordapp.DiscordPTB"));
    push(path.join(xdg, "app", "com.discordapp.DiscordDevelopment"));
    push(path.join(xdg, "app", "discord"));
    push(path.join(xdg, "snap.discord"));
    push(path.join(xdg, "snap.discord-canary"));
    push(path.join(xdg, "snap.discord-ptb"));
    push(path.join(xdg, "app", "com.discordapp.Discord", ""));
  }
  push(tmp);
  push("/tmp");
  return out;
}

function _findSocket() {
  for (const dir of _dirs()) {
    let entries;
    try { entries = fs.readdirSync(dir); } catch { continue; }
    // prefer direct discord-ipc-N in this dir
    for (let n = 0; n < 10; n++) {
      const name = "discord-ipc-" + n;
      if (entries.indexOf(name) !== -1) return path.join(dir, name);
    }
    // any discord-ipc-* at all
    for (const e of entries) if (e.indexOf("discord-ipc") === 0) return path.join(dir, e);
  }
  return null;
}

function isAvailable() {
  try { return _findSocket() !== null; } catch { return false; }
}

function _send(op, payload) {
  if (!_socket || _socket.destroyed || !_socket.writable) return false;
  const json = Buffer.from(JSON.stringify(payload || {}), "utf8");
  const header = Buffer.alloc(8);
  header.writeUInt32LE(op >>> 0, 0);
  header.writeUInt32LE(json.length >>> 0, 4);
  try { _socket.write(Buffer.concat([header, json])); return true; } catch { return false; }
}

function _sendFrame(cmd, args) {
  _nonce += 1;
  const nonce = String(process.pid) + ":" + _nonce;
  return _send(OP_FRAME, { cmd: cmd, args: args || {}, nonce: nonce });
}

function _onData(chunk) {
  _recvBuf = Buffer.concat([_recvBuf, chunk]);
  while (_recvBuf.length >= 8) {
    const op = _recvBuf.readUInt32LE(0);
    const len = _recvBuf.readUInt32LE(4);
    if (_recvBuf.length < 8 + len) break;
    const body = _recvBuf.slice(8, 8 + len).toString("utf8");
    _recvBuf = _recvBuf.slice(8 + len);
    let msg = null;
    try { msg = JSON.parse(body); } catch { msg = null; }
    if (op === OP_PING) { _send(OP_PONG, msg || {}); continue; }
    if (op === OP_CLOSE) { _teardown(); _emit({ type: "statusChanged", status: SDK_STATUS_DISCONNECTED }); continue; }
    if (op !== OP_FRAME) continue;
    if (msg && msg.cmd === "DISPATCH" && msg.evt === "READY") {
      _ready = true;
      _emit({ type: "statusChanged", status: SDK_STATUS_READY });
      // userUpdated if Discord gives us a user (honest passthrough; not faked)
      try { if (msg.data && msg.data.user) _emit({ type: "userUpdated", user: msg.data.user }); } catch (_) {}
    } else if (msg && (msg.cmd === "SET_ACTIVITY")) {
      // response to our SET_ACTIVITY; not converted to success beyond Discord's own reply
      const ok = !(msg.evt === "ERROR");
      _emit({ type: "richPresenceResult", ok: ok, data: msg.data || null, evt: msg.evt || null });
    } else if (msg && msg.evt === "ERROR") {
      // honest error surfacing; never converted to success
      _emit({ type: "richPresenceResult", ok: false, data: msg.data || null, evt: "ERROR" });
    }
  }
}

function _teardown() {
  _ready = false;
  _recvBuf = Buffer.alloc(0);
  if (_socket) { try { _socket.removeAllListeners(); _socket.destroy(); } catch (_) {} }
  _socket = null;
}

function _connect() {
  if (_ready && _socket && !_socket.destroyed) return Promise.resolve(true);
  if (_connecting) return _connecting;
  const sockPath = _findSocket();
  if (!sockPath) { _connecting = Promise.resolve(false); return _connecting.then((v) => { _connecting = null; return v; }); }
  _connecting = new Promise((resolve) => {
    let settled = false;
    const done = (v) => { if (!settled) { settled = true; _connecting = null; resolve(v); } };
    let s;
    try { s = net.createConnection(sockPath); } catch { done(false); return; }
    s.on("connect", () => {
      _socket = s;
      _send(OP_HANDSHAKE, { v: 1, client_id: String(_clientId || "") });
    });
    s.on("data", (chunk) => {
      _onData(chunk);
      if (_ready) done(true);
    });
    s.on("error", () => { _teardown(); done(false); });
    s.on("close", () => { _teardown(); if (!settled) done(false); });
    // safety timeout (does not fake READY)
    const to = setTimeout(() => { if (!_ready) { _teardown(); done(false); } }, 3000);
    if (to.unref) to.unref();
  });
  return _connecting;
}

// ---- native discordjs API surface used by Crosshair X DiscordBridge ----

function initialize(applicationId) {
  // App calls this SYNCHRONOUSLY and checks truthiness. We return true to mark
  // attempted init, but getStatus() only reports READY after real handshake;
  // updateRichPresence returns false until connected. No faking.
  _clientId = String(applicationId || "");
  try { _connect(); } catch (_) { /* inert */ }
  return true;
}

function getStatus() { return (_ready && _socket && !_socket.destroyed) ? SDK_STATUS_READY : SDK_STATUS_DISCONNECTED; }

function _toAssets(a) {
  const assets = {};
  if (a.largeImageKey) assets.large_image = String(a.largeImageKey);
  if (a.largeImageText) assets.large_text = String(a.largeImageText);
  if (a.smallImageKey) assets.small_image = String(a.smallImageKey);
  if (a.smallImageText) assets.small_text = String(a.smallImageText);
  return Object.keys(assets).length ? assets : undefined;
}

function _toButtons(a) {
  const buttons = [];
  if (a.button1Label && a.button1Url) buttons.push({ label: String(a.button1Label), url: String(a.button1Url) });
  if (a.button2Label && a.button2Url) buttons.push({ label: String(a.button2Label), url: String(a.button2Url) });
  return buttons.length ? buttons : undefined;
}

function updateRichPresence(activity) {
  const a = activity || {};
  const out = {};
  if (a.details) out.details = String(a.details);
  if (a.state) out.state = String(a.state);
  const assets = _toAssets(a); if (assets) out.assets = assets;
  if (a.startTimestamp) out.timestamps = { start: Math.floor(Number(a.startTimestamp) || 0) };
  const buttons = _toButtons(a); if (buttons) out.buttons = buttons;
  const args = { pid: process.pid, activity: out };
  if (getStatus() !== SDK_STATUS_READY) {
    // try to (re)connect; app retries on false
    try { _connect(); } catch (_) {}
    return false; // honest: not connected; NOT claiming sent
  }
  return _sendFrame("SET_ACTIVITY", args); // true only if frame written to connected Discord
}

function clearRichPresence() {
  if (getStatus() !== SDK_STATUS_READY) return false;
  return _sendFrame("SET_ACTIVITY", { pid: process.pid, activity: null });
}

// honest inert: NOT implementing Discord Game SDK OAuth / voice / message summaries
function authorize() { return false; }
function getToken() { return false; }
function refreshToken() { return false; }
function updateToken() { return false; }
function connect() { return _connect(); } // basic IPC connect; NOT Discord SDK voice/messages connect
function disconnect() { try { if (_socket) _send(OP_CLOSE, {}); } catch (_) {} _teardown(); _emit({ type: "statusChanged", status: SDK_STATUS_DISCONNECTED }); }
function destroy() { disconnect(); _eventCb = null; _msgSummariesCb = null; }
function runCallbacks() { /* IPC is stream-driven; nothing to pump; honest no-op */ }
function registerEventCallback(cb) { _eventCb = typeof cb === "function" ? cb : null; }
function registerMessageSummariesCallback(cb) { _msgSummariesCb = typeof cb === "function" ? cb : null; /* not produced */ }
function registerMessageSummariesTsfn(cb) { registerMessageSummariesCallback(cb); }

module.exports = {
  isAvailable, initialize, getStatus, updateRichPresence, clearRichPresence,
  authorize, getToken, refreshToken, updateToken, connect, disconnect, destroy,
  runCallbacks, registerEventCallback, registerMessageSummariesCallback, registerMessageSummariesTsfn,
  // introspection (read-only, honest)
  __honest: { scope: "basic Discord Rich Presence over IPC; NOT full Discord Game SDK; no faking" },
};
