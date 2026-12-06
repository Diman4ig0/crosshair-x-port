"use strict";
const fs = require("fs");
const path = require("path");
/**
 * Stub for a Windows-only module, Linux port of Crosshair X.
 *
 * Why not a Proxy over functions
 *
 * The Vite bundle wraps imports like this:
 *
 *     const ns = _interopNamespaceDefault(require("koffi"));
 *
 * and _interopNamespaceDefault does `for (const k in module)` and COPIES the keys
 * into a new object. A Proxy over a function is not enumerated by for...in, so
 * the copy comes out empty and ns.types gives undefined. The first launch of the
 * application crashed on exactly that.
 *
 * So: the stub must be a plain object with every key the bundle touches
 * enumerated. Unknown keys are enumerated too, but marked, otherwise the copy
 * loses them.
 *
 * What the stub does
 *
 * It does not pretend the module works. It lets the application start and writes
 * to stderr exactly what the application was trying to do through Win32. The
 * real Linux implementations are written from that log.
 *
 * What it does NOT do
 *
 * It does not tell the application that a capability is missing. The application
 * has to report that itself, through `crosshair-x --diagnose` and in the UI.
 * Otherwise the user sees "works" while smart toggle quietly does nothing.
 */

/**
 * Linux equivalent of HKCU\Software\Valve\Steam\SteamPath: the real Steam
 * installation root on this machine (mirrors linux/tools/steam_path.py, read
 * only). Lets the bundle's findSteamPath() locate Steam libraries and index
 * installed games instead of "Indexed 0 games". No registry is written.
 */
const STEAM_CANDIDATES = (() => {
  const h = require("os").homedir();
  const xdg = process.env.XDG_DATA_HOME || path.join(h, ".local/share");
  const cands = [];
  if (process.env.STEAM_DIR) cands.push(process.env.STEAM_DIR);
  cands.push(
    path.join(xdg, "Steam"),
    path.join(h, ".local/share/Steam"),
    path.join(h, ".steam/root"),
    path.join(h, ".steam/steam"),
    path.join(h, ".steam"),
    path.join(h, ".var/app/com.valvesoftware.Steam/.local/share/Steam"),
    path.join(h, ".var/app/com.valvesoftware.Steam/data/Steam"),
  );
  return cands;
})();

function _steamRoot() {
  for (const c of STEAM_CANDIDATES) {
    try { if (!fs.statSync(c).isDirectory()) continue; } catch { continue; }
    const steamapps = path.join(c, "steamapps");
    const vdf1 = path.join(c, "steamapps", "libraryfolders.vdf");
    const vdf2 = path.join(c, "libraryfolders.vdf");
    const userdata = path.join(c, "userdata");
    if (fs.existsSync(steamapps) || fs.existsSync(vdf1) || fs.existsSync(vdf2) || fs.existsSync(userdata)) return c;
  }
  for (const c of STEAM_CANDIDATES) {
    try { if (fs.statSync(c).isDirectory()) return c; } catch { continue; }
  }
  return null;
}

/** The declared API of a specific module. */
const KNOWN_API = {
  // koffi: FFI into Win32.
  // The type system is declared explicitly: the bundle builds aliases on it
  // (uint8 -> BYTE -> LPBYTE and so on) at module top level.
  koffi: {
    types: new Proxy(
      {},
      {
        get: (_t, p) => {
          if (typeof p === "symbol") return undefined;
          note("koffi.types", String(p));
          return String(p);
        },
      },
    ),
    load: (dll) => {
      note("koffi.load", String(dll));
      // Library stub: any symbol returns a stub function.
      return new Proxy(
        {},
        {
          get: (_t, sym) => {
            if (typeof sym === "symbol") return undefined;
            note("koffi.load", `${dll} :: ${String(sym)}`);
            const fn = () => undefined;
            return fn;
          },
        },
      );
    },
    alias: (name, type) => {
      note("koffi.alias", `${name} <- ${String(type)}`);
      return String(name);
    },
    pointer: (type) => {
      note("koffi.pointer", String(type));
      return `ptr(${String(type)})`;
    },
    opaque: (name) => {
      note("koffi.opaque", String(name));
      return String(name);
    },
    out: (type, value) => {
      note("koffi.out", String(type));
      return value;
    },
    func: () => () => undefined,
    async: () => () => undefined,
    decode: (v) => v,
    encode: (v) => v,
    stdcall: false,
  },

  // wineventjs: active window, processes.
  // This is the core of "which game is on screen" and of smart toggle.
  wineventjs: {
    getCurrentSessionId: () => {
      note("wineventjs", "getCurrentSessionId");
      return "linux-session";
    },
    getIconForExe: (exe) => {
      note("wineventjs", `getIconForExe(${String(exe)})`);
      return "";
    },
    getProcessList: () => {
      note("wineventjs", "getProcessList");
      return [];
    },
    getProcessPath: (pid) => {
      note("wineventjs", `getProcessPath(${String(pid)})`);
      return "";
    },
    isProcessRunning: (name) => {
      note("wineventjs", `isProcessRunning(${String(name)})`);
      return false;
    },
    isProcessRunningElevated: (name) => {
      note("wineventjs", `isProcessRunningElevated(${String(name)})`);
      return false;
    },
    onSystemForeground: (cb) => {
      note("wineventjs", "onSystemForeground(subscribe)");
      // Keep the subscription so the application can remove it later.
      state.subscribers.push(cb);
      return { remove: () => {} };
    },
  },

  // wininputjs: global keyboard and mouse hook.
  wininputjs: {
    setInputCallback: (cb) => {
      note("wininputjs", "setInputCallback(subscribe)");
      state.subscribers.push(cb);
      return { remove: () => {} };
    },
  },

  // xinputjs: gamepad state.
  xinputjs: {
    isConnected: () => false,
    getState: () => null,
    getVibration: () => null,
    setVibration: () => false,
    onStateChanged: (cb) => {
      state.subscribers.push(cb);
      return { remove: () => {} };
    },
  },

  // ds5js: DualSense.
  ds5js: {
    tryConnect: () => false,
    isConnected: () => false,
    getState: () => null,
    on: () => undefined,
    connect: () => false,
  },

  // node-hid: HID gamepads.
  "node-hid": {
    devices: [],
    HID: class HID {
      constructor() {
        note("node-hid", "new HID()");
      }
      on() {}
      open() {
        note("node-hid", "HID.open()");
        return false;
      }
      close() {}
    },
  },

  // cpgwinrt: WinRT, launching UWP.
  cpgwinrt: {
    launcher: {
      launch: (id) => {
        note("cpgwinrt.launcher", `launch(${String(id)})`);
        return Promise.resolve(false);
      },
    },
    packageManager: {
      // The Windows Gaming Bar / UWP extension of Crosshair X. There is no Game
      // Bar extension on Linux, so "installed" is always false.
      isPackageInstalled: (name) => {
        note("cpgwinrt", `isPackageInstalled(${String(name)}) -> false`);
        return false;
      },
      getPackage: () => Promise.resolve(null),
      getPackages: () => Promise.resolve([]),
    },
  },

  // winreg: the Windows registry.
  //
  // Note: the bundle calls the module ITSELF as a constructor,
  //     new (require("winreg"))({ hive, key })
  // and not winreg.Registry. So the export has to be a function carrying the
  // static properties HKLM/HKCU. The first version of this stub returned an
  // object, and the application crashed with
  // "_0x31a654 is not a constructor".
  //
  // There is no registry on Linux. A real port moves these calls into the XDG
  // config; the stub exists only to reach the point where the fate of MachineGuid
  // is decided, since it goes to Sentry as the user id.
  winreg: Object.assign(
    function WinregStub(opts) {
      note("winreg", `new WinregStub(${JSON.stringify(opts && opts.key)})`);
      this.Key = opts && opts.key;
    },
    {
      HKLM: "HKLM",
      HKCU: "HKCU",
      HKCR: "HKCR",
      HKU: "HKU",
      HKCC: "HKCC",
      Registry: "Registry",
      get(name, cb) {
        note("winreg", `get(${String(name)})`);
        if (typeof cb !== "function") return;
        const key = String(this.Key || "");
        // Map the Windows SteamPath registry value to the real Linux Steam root.
        if (key.toLowerCase() === "\\software\\valve\\steam" && String(name).toLowerCase() === "steampath") {
          const root = _steamRoot();
          if (root) return cb(null, { value: root });
        }
        cb(null, {});
      },
      set(name, value, type, cb) {
        note("winreg", `set(${String(name)})`);
        const done = typeof type === "function" ? type : cb;
        if (typeof done === "function") done(null);
      },
      values(cb) {
        note("winreg", "values()");
        if (typeof cb === "function") cb({});
      },
      keys(cb) {
        note("winreg", "keys()");
        if (typeof cb === "function") cb([]);
      },
      deleteKey(cb) {
        note("winreg", "deleteKey()");
        if (typeof cb === "function") cb(null);
      },
    },
  ),

  // @centerpoint-gaming/steamworks.js: Steam.
  "@centerpoint-gaming/steamworks.js": {
    init: () => false,
    SteamAPI: () => null,
    apps: {},
    utils: {},
    store: {},
    input: {},
  },

  // discordjs: Discord Rich Presence.
  discordjs: {
    Client: function ClientStub() {
      note("discordjs", "new Client()");
      this.user = {
        setActivity: function () { return Promise.resolve(); },
        clearActivity: function () { return Promise.resolve(); },
      };
      this.login = function () {
        note("discordjs", "Client.login()");
        return Promise.resolve();
      };
      this.on = function () {};
      this.destroy = function () {};
    },
  },
};

const state = { subscribers: [] };

function note(mod, detail) {
  try {
    process.stderr.write(`[STUB:${mod}] ${detail}\n`);
  } catch (_) {
    /* stderr may be closed during an abnormal exit */
  }
}

/**
 * Build a stub: a plain object with the declared API plus a Proxy for unknown
 * keys. A plain object is needed so that for...in can see the keys.
 */
function build(moduleName, api) {
  const target =
    typeof api === "function"
      ? api // constructor module (winreg)
      : Object.assign(Object.create(null), api);

  // Methods that receive an instance under `new`. They are taken from the
  // function prototype: get/set/values/keys/deleteKey are declared as its
  // properties, and an instance has to behave the same way with its own key.
  const proto =
    typeof api === "function"
      ? Object.assign(Object.create(null), api, {
          constructor: undefined,
          length: undefined,
          name: undefined,
          prototype: undefined,
        })
      : null;

  return new Proxy(target, {
    construct(t, args) {
      note(moduleName, `new (${args.length} args)`);
      if (!proto) return {};
      const inst = Object.create(proto);
      const opts = args[0];
      inst.Key = opts && opts.key;
      return inst;
    },
    get(t, prop) {
      if (prop in t) return t[prop];
      if (typeof prop === "symbol") return undefined;
      if (prop === "then") return undefined; // not thenable, otherwise await breaks
      note(moduleName, `unknown property .${String(prop)}`);
      // Return a stub function: code like `if (mod.x) ...` gets a truthy value
      // and takes the "available" branch instead of throwing a TypeError.
      const child = function () {
        note(moduleName, `${String(prop)}(...)`);
        return undefined;
      };
      Object.defineProperty(t, prop, { value: child, enumerable: true, configurable: true });
      return child;
    },
    has(t, prop) {
      // Truthful `in`: declared keys are on the target, unknown keys are added
      // to it by the get trap below. Never claim an untouched property exists:
      // capability checks like `"foo" in stub` must not all return true.
      // for...in still copies the target's enumerable keys for Vite interop.
      return Reflect.has(t, prop);
    },
  });
}

/**
 * Stub factory.
 *
 * Why a factory and not a module.exports of a template: Node caches modules. If
 * every stub did `module.exports = require("./stub-template")`, the first one
 * loaded would set process.env.__STUB_NAME and ALL the others would get its API.
 * On the very first launch koffi got the wineventjs stub
 * (koffi.__stubName === "winreg"), because wineventjs is required first.
 *
 * The cache here is keyed by name, so each module gets its own API.
 */
const CACHE = new Map();

function createStub(name) {
  if (CACHE.has(name)) return CACHE.get(name);
  const stub = build(name, KNOWN_API[name] || {});
  Object.defineProperty(stub, "__stubName", { value: name, enumerable: false });
  CACHE.set(name, stub);
  return stub;
}

module.exports = { createStub, KNOWN_API };
