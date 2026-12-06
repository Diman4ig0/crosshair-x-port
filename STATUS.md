PORT STATUS
===========

Port version: **Stable alpha v0.5** (see VERSION).
Source version: Crosshair X 15.5.6 (Steam AppID 1366800).
Steam integration current-machine snapshot: docs/STEAM_INTEGRATION.md.
Verified on: Hyprland 0.56.2, Wayland, Electron 31.7.7, XWayland.

Labels are used strictly. WORKS means verified live on this machine, not "should
work".


WORKS
-----

Original interface
  WORKS
  Window screenshot: welcome screen, every menu section, theme. Frontend
  unchanged byte for byte, 637 files in out/renderer/ load as-is.

Overlay window above other windows
  WORKS
  hyprctl: pinned true, float true. Uses the pin rule, not special:alwaysover:
  the special layer is not drawn above a borderless game window. Measurement:
  92 crosshair pixels over normal windows, 0 in Deadlock.

Overlay centring
  WORKS
  Native Wayland gave 425x481 at (1066,598). XWayland gives 960x540 at
  (480,270), exactly the monitor bounds.

Clicks pass through the overlay
  WORKS
  Confirmed manually by the user. At the X level the pointer over the overlay
  lands on the root window.

Tray icon
  WORKS
  logo.ico reads as an empty image on Linux. After PNG extraction 256x256,
  displays correctly.

Settings and profiles
  WORKS
  75 settings keys and 10 profile fields save and load. Migrations 0.0.0 to
  15.2.0 without errors.

Hotkeys
  WORKS
  GlobalHook configured, Electron globalShortcut works on X11/XWayland.

Monitor detection
  WORKS
  DisplaySelection finds the monitor and centres on it.

Custom cursor, applied from the application interface
  WORKS, with linux/cursor-adapter/
  Verified on Hyprland. Applying all 17 states produced 75 cursor names; applying
  one produced 5 with the remainder inherited from the previous theme; a reset
  restored the theme that was active before. Without the adapter the feature does
  nothing, because the application reaches the system cursor only through Win32
  SetSystemCursor.


PARTIALLY WORKS
---------------

Active game detection
  PARTIALLY WORKS
  wineventjs is stubbed, so the active window is not detected. The games database
  holds Windows names (cs2.exe, rustclient.exe), Linux needs a name mapping.

Steam path
  PORT-LEVEL WORKS; APP-LEVEL PARTIAL
  Port-level discovery works and is used for easy installation:
  linux/tools/steam_path.py finds Steam root + libraries (libraryfolders.vdf,
  separate libraries) + the user's own Crosshair X + app.asar; install.sh uses
  it; TUI uses it. App-level: the application itself looks up Steam in the
  Windows registry via winreg.get("SteamPath"); the winreg shim returns empty,
  hence "Indexed 0 games" inside the app. No piracy; reads only.

Dragging the overlay
  PARTIALLY WORKS
  movable false in Electron does not forbid dragging, the compositor does it.
  Hyprland 0.56 has no no_drag field in window_rule, and the
  hl.dsp.window.move() dispatcher does not work on this window. No solution
  found.

Overlay on other workspaces
  PARTIALLY WORKS
  pin binds the window to the workspace where it was created. On another
  workspace there is no overlay, the application has to be restarted. No
  inconvenience during a game.


NOT IMPLEMENTED YET
-------------------

Steamworks
  PASSTHROUGH CABLE IMPLEMENTED; REAL BINDING NOT BUNDLED; NOT FAKING
  @centerpoint-gaming/steamworks.js shim is no longer a pure no-op stub. It is
  a transparent passthrough 'cable': it loads the REAL MIT napi-rs Linux
  @centerpoint-gaming/steamworks.js (x86_64-unknown-linux-gnu) if provided
  (./real or CROSSHAIR_X_STEAMWORKS_JS) + libsteam_api.so + running Steam +
  appid 1366800 + ownership, then FORWARDS every call unchanged to real
  Steamworks (userStats/setAchievement/storeStats, workshop/UGC, apps, friends,
  overlay, input, store, restartAppIfNecessary, electronEnableSteamOverlay,
  runCallbacks@30Hz), re-throwing errors, NOT inventing methods, NOT claiming
  capability, NOT converting failure to success. It does NOT fake
  achievements/stats/Workshop, does NOT bypass Steam DRM/licensing/Steamworks,
  does NOT patch steam_api64.dll. Real binding NOT bundled; app-level
  (app sets unlocker/incrementer; userStats/UGC wiring; appid; ownership;
  achievement definitions in Steamworks) NOT verified; NOT faking. Building
  helper linux/tools/steamworks_linux.sh. If real binding absent/init fails ->
  inert object, honest, no success. CORRECTED earlier:
  @centerpoint-gaming/steamworks.js is currently replaced by a stub. CORRECTED:
  it is NOT a sourceless Windows-only binary. The shipped package v0.5.0 is
  MIT-licensed, built with napi-rs, ships JS + native .node, declares
  x86_64-unknown-linux-gnu (requires dist/linux64/steamworksjs.linux-x64-gnu.node
  on Linux), source at github.com/Centerpoint-Gaming/steamworks.js. The shipped
  Crosshair X contains ONLY win64 steamworksjs.win32-x64-msvc.node +
  steam_api64.dll; no Linux .node and no libsteam_api.so shipped. Implementing
  Steamworks on Linux would need a built Linux binding + libsteam_api.so
  (Steamworks SDK; not bypassing anything) + appid 1366800 + Steam + ownership
  + real calls; NOT implemented and NOT faking. Workshop, achievements,
  statistics. Policy: no bypassing DRM/licensing, no patching steam_api64.dll,
  no faking stats/achievements.

Discord Rich Presence
  PARTIALLY WORKS (was NOT IMPLEMENTED)
  `discordjs` is no longer a pure stub on Linux: `linux/shims/discordjs` is a
  real **Discord Rich Presence over local Discord IPC** bridge (unix
  `discord-ipc-N`, `SET_ACTIVITY`, no OAuth needed for basic presence; no
  faking; inert if Discord absent; `getStatus` READY only after real handshake;
  `updateRichPresence`/`clearRichPresence` return whether frame was written).
  Verified read-only on a live Discord + own `DISCORD_APPLICATION_ID`
  (1498738880260866179); **app-level through Crosshair X verified:** `[DiscordBridge]
  SDK initialized`, `[RichPresence] SDK ready`, `Pushing activity`, no retry;
  presence sent to your own Discord via local IPC; `signed in as ?` not faked.
  NOT implemented (honest inert): full Discord **Game SDK** OAuth
  `authorize/getToken/refreshToken/updateToken`, Discord SDK voice/connect,
  `messageSummaries`, provisional accounts; `runCallbacks` beyond status. Not a
  DRM change; no game injection; no anti-cheat.

Autostart
  PORT-LEVEL WORKS
  linux/tools/autostart.py --install writes an XDG .desktop to
  ~/.config/autostart/crosshair-x.desktop (Exec=<repo>/run.sh); --remove,
  --show, --dry-run; also in tui.py (AUTOSTART). Nothing is enabled silently.
  Requires an XDG-autostart-aware session; bare tiling WMs need
  `exec .../run.sh` in compositor config. The APPLICATION'S OWN autostart
  toggle still cannot work: winreg shim is empty. Not a Steam/DRM change.

Steamworks (read-only verified on a real session; NOT faking; NOT DRM bypass)
  VERIFIED: real Linux binding steamworksjs.linux-x64-gnu.node (ceifa 0.4.0) +
  libsteam_api.so + logged-in Steam + appid 1366800 + ownership ->
  sw.init(1366800) INIT OK; apps.isSubscribedApp(1366800)=true;
  apps.isAppInstalled(1366800)=true; apps.appInstallDir(1366800)=<install dir>;
  utils.getAppId()=1366800; achievement.names() returns 17 Steam achievements
  (ACH_FIRST_CROSSHAIR, ACH_APPLY_*, ACH_DOWNLOADS_*, ...);
  Steam API loaded steamclient.so; Steam ID 76561199057355889.
  REQUIRED API confirmed by linux/tools/steamworks_introspect.js:
  achievement activate/isActivated/clear/names; stats getInt/setInt/store/
  resetAll; apps isSubscribedApp/isAppInstalled/appInstallDir; workshop
  subscribe/unsubscribe/state/installInfo/downloadInfo/download/getItems/
  getAllItems/getUserItems/deleteItem; overlay activateToWebPage;
  callback.SteamCallback; internalInit/runCallbacks@30Hz/restartAppIfNecessary.
  App-level calls found in app bundles: client.achievement.activate(...)+
  stats.store(); setAchievementUnlocker->SteamAchievements->client...;
  client.stats.setInt/getInt; client.workshop.*; client.apps.*;
  overlay.activateToWebPage.
  `setAchievement` + `store` end-to-end -> real Steam achievement: **WORKS
  (user-confirmed on this machine; independently read-only verified; no faking;
  no changes made by us; not re-tested writing by us; writing needs explicit
  consent + cannot be undone).** Pressing Play through the PORT triggering
  app-level `setAchievement`+`store` is user-reported; app-level calls observed
  (`steamworks.stats.setInt/store->true`, `steamworks.*` forwarded). NOT
  verified v0.5.0 scoped package binding == this v0.4.0 base build.
  No DRM/licensing bypass; no faking; only real calls to real Steam.

Game detection
  PORT-LEVEL PARTIAL; APP-LEVEL NOT IMPLEMENTED YET
  linux/tools/game_detect.py (read-only, best-effort): lists installed Steam
  games (appmanifest_*.acf + libraryfolders.vdf), heuristic running-game
  detection from /proc + steam_app_<appid>, best-effort active window
  (hyprctl/swaymsg/niri/xdotool). App-level game detection still NOT wired:
  wineventjs is a stub returning nothing and the games database holds Windows
  names (cs2.exe, rustclient.exe); still needs a Linux process-name mapping +
  a working Linux wineventjs (X11 _NET_ACTIVE_WINDOW / Wayland
  wlr-foreign-toplevel / XDG activation) + DB mapping. No injection/anti-cheat.


NOT POSSIBLE ON THIS DISPLAY SERVER
-----------------------------------

Windows Gaming Bar extension
  NOT POSSIBLE ON THIS DISPLAY SERVER
  UWP and Game Bar are part of Windows. There is none in Hyprland or X11, and
  the cpgwinrt stub correctly reports "not installed".

"Above all workspaces" on GNOME
  NOT POSSIBLE ON THIS DISPLAY SERVER
  Mutter gives an ordinary application no such rule. A GNOME Shell extension is
  required.

Transparent click-through window on native Wayland
  NOT POSSIBLE ON THIS DISPLAY SERVER
  Electron does not implement setting the input region on Wayland. Hence the
  XWayland launch.


KNOWN ERRORS
------------

TypeError: object null is not iterable in renderer, twice at startup
  No user impact. Occurs after the splash closes, synchronously with the Discord
  bridge call. Present on Windows too, judging by the code.

Electron sandboxed_renderer.bundle.js script failed to run, sandbox enabled
  No user impact. 2 of 5 renderers, all still isolated, both windows work.
  Absent with --no-sandbox. Cause not established.

Fontconfig invalid attribute 'xsi:nil' warnings
  No user impact. A fontconfig configuration bug on the system, not the port.

Autofill.enable failed
  No user impact. An internal DevTools call.

The mouse cursor differs in this application and in Steam, but not elsewhere
  Environmental, not a port defect. Both affected windows are X11 clients: this
  one runs through XWayland (--ozone-platform=x11, required for click-through),
  and the Steam window is steamwebhelper, also X11. Native Wayland applications
  take the cursor from the compositor and from gsettings, while X11 clients take
  it from the X server. On the test machine xsettingsd was not running and Xwayland
  had no XCURSOR_THEME, so the X server fell back to its built-in cursor.
  Measured: Steam window WM_CLASS "steamwebhelper"/"steam", Crosshair X
  WAYLAND_DISPLAY unset with DISPLAY set.
  Fixing it means configuring the X11 cursor theme, not changing the port.

The custom cursor feature in the application is inert on its own
  The implementation calls Win32 SetSystemCursor, which needs FFI. koffi is a stub
  here, so the call cannot succeed: the file is written and nothing happens.
  Works only with the companion tool in linux/cursor-adapter/ — see the custom
  cursors section in README.md.

mousex work is paused
  The separate mousex-adapter / mousex-* cursor effort is marked WORK PAUSED
  in this port; linux/cursor-adapter is the supported custom-cursor path.
  Conflict note retained: do not run mousex-adapter.service together with
  linux/cursor-adapter (both write the cursor theme).

  RESOLVED (item 6): linux/cursor-adapter now refuses to apply the cursor
  theme while mousex-adapter.service is active (watch and apply -force both
  back off and exit 0 without touching gsettings/hyprctl). Run one or the
  other: mousex-adapter.service stays active+enabled per user choice;
  crosshairx-cursor-adapter.service stays disabled. See
  linux/cursor-adapter/README.md "Conflict with mousex-adapter".

A custom cursor replaces the pointer over the whole desktop
  By design, not a defect. The cursor belongs to the compositor, so the theme
  applies system-wide and cannot be scoped to the application's own windows.
  Games that grab the pointer hide the cursor and draw their own, so this has no
  effect there. gamescope --cursor is the route for those, and is not
  implemented.


WHERE TO LOOK FOR WHAT REMAINS
------------------------------

Steamworks
  linux/shims/@centerpoint-gaming/ holds the stub shape. Needs a real
  steamworks.js for Linux or a bridge to ~/.steam/steam.so.

Steam path
  steamapps/libraryfolders.vdf, "path" key.

Active window
  instead of wineventjs: X11 uses _NET_ACTIVE_WINDOW, Wayland uses
  wlr-foreign-toplevel or the XDG activation protocol.

Autostart
  ~/.config/autostart/crosshair-x.desktop with Exec=<repo>/run.sh
  (linux/tools/autostart.py --install; see PORT-LEVEL WORKS above).

Game name mapping
  out/main/GameDetection/known_games.json, exeNames field.


WHAT THIS PORT DOES NOT DO
--------------------------

  - bypassing Steam DRM or licensing
  - modifying game files or their memory
  - injecting code into processes
  - bypassing anti-cheat
  - faking Steam achievements

What is ported is the application, a shell around a crosshair. Everything
concerning third-party games is left untouched.


CURRENT MACHINE — Steam integration (Stable alpha v0.5 snapshot)
----------------------------------------------------------------
Honest current-machine state; full detail in docs/STEAM_INTEGRATION.md.
- Port version: **Stable alpha v0.5** (VERSION). Source app Crosshair X 15.5.6,
  appid 1366800.
- @centerpoint-gaming/steamworks.js = transparent passthrough cable shim; NOT
  a stub, NOT faking, NOT DRM bypass.
- Real Linux binding PRESENT on this machine but NOT bundled in repo:
  steamworksjs.linux-x64-gnu.node + libsteam_api.so (e.g. `real/` in the old
  copy + /tmp source + cargo checkout). Real base ~ceifa 0.4.0; shipped app
  references v0.5.0; equality NOT verified. Original shipped app win64 only.
- Wired by steam-launch.sh (SteamAppId/SteamGameId=1366800; CROSSHAIR_X_
  STEAMWORKS_JS + real/ + LD_LIBRARY_PATH; clears overlay LD_PRELOAD); run.sh
  alone NOT enough. Steam running + logged in + appid 1366800 + ownership.
- READ-ONLY VERIFIED + user-confirmed: init OK; SteamAPI_Init steamclient.so;
  isSubscribedApp=true; isAppInstalled=true; appInstallDir=<.../CrosshairX>;
  getAppId=1366800; apps/achievement/stats/workshop/overlay; **17 achievements**;
  workshop.*; **Steam Workshop items working** (steam:<id>+UGC); stats
  setInt->true + store->true observed.
- app-level `setAchievement`+`store`->real achievement: **WORKS
  (user-confirmed; read-only independently verified; no faking; not re-tested
  writing by us; writing needs explicit consent; cannot be undone).**
- NOT CLAIMED: stats-write / Workshop-write app-level independently verified;
  nothing faked; no changes made by us; no DRM/licensing bypass; repo keeps
  conservative NOT IMPLEMENTED/NOT VERIFIED where not proven.
