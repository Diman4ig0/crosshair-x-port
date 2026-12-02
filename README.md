CROSSHAIR X — LINUX PORT — **Stable alpha v0.5**
==============================

(Port version in `VERSION`. Source app Crosshair X 15.5.6, Steam appid 1366800.
Steam integration status: `docs/STEAM_INTEGRATION.md`.)

A port of Crosshair X to Linux. Its purpose is to show which parts of the
application are actually tied to Windows, and how few of them there are.

Verified live: the application launches and shows its original interface. The
frontend is byte-for-byte unchanged.


WHAT THIS ARCHIVE IS
--------------------

This archive is a delta, not a copy of the application. No Crosshair X code is
in it.

Included:
  - bundle patches, each with a rationale
  - stubs for the Windows modules
  - an installer that unpacks app.asar from the installed Steam copy
  - compositor configurations
  - tools and documentation

Not included:
  - the unpacked out/ directory (application code)
  - node_modules/
  - screenshots or binary files from the application
  - DRM, Steamworks, Steam licensing
  - anything that circumvents Steam restrictions

The reason is simple: there is no need to forward anyone's code into other
repositories, and a delta is enough to accept a port. The installer builds the
port from the copy already in Steam.


QUICK START
-----------

    ./install.sh                  # finds app.asar in the Steam libraries and builds
    ./run.sh                      # launch

or use the terminal UI (Python 3 standard library only, no extra packages):

    python3 tui_min.py           # ONLY UI: 1 Install / 2 Update / 3 Uninstall
    python3 tui_min.py install    # scriptable CLI modes

See TUI below.

What install.sh does: unpacks app.asar, copies resources/, writes a package.json
without the Windows-only dependencies, installs the npm packages, applies the
patches, and extracts the tray icon. Steam files are left alone.

Requires Node.js 18+. The first launch takes about a minute because Electron is
downloaded.


LAYOUT
------

    install.sh                    build the port from a Steam copy
    tui_min.py                    ONLY UI: Install / Update / Uninstall
    run.sh                        launch
    steam-launch.sh               launch from Steam (sets SteamAppId)
    STATUS.md                     what works, what does not, what is impossible
    patches/
      patches.json                all bundle patches with rationale
      apply.py                    apply and revert
    linux/
      cursor-adapter/            makes the custom cursor feature work on Linux
        README.md                 what it does and how to verify it
        main.go                   CLI
        cur.go                    .cur reader
        xcursor.go                Xcursor writer
        mapping.go                the 17 cursor states and their X11 names
        theme.go                  theme building, resampling, applying
        watch.go                  polling and reset handling
        selftest.go               colour probe for verifying cursor names
      shims/                      stubs for Windows modules, as npm packages
      tools/
        asar_ls.py                standalone Electron asar reader
        ico2png.py                extract a PNG icon from an .ico
        steam-shortcut.py         add a shortcut to Steam
    compositor/
      README.md                   compositor support, what is verified and what is not
    docs/
      PORT_ANALYSIS.md            analysis of the source and Windows binding points
      SECURITY.md                 security review of the port and of the original


TUI (3 options only)
--------------------

`tui_min.py` is the ONLY UI (Python 3 stdlib). Full `tui.py` archived in
`archive/`; nothing else needed.

    python3 tui_min.py              # numbered menu: 1 Install / 2 Update / 3 Uninstall
    python3 tui_min.py install      # same, scriptable
    python3 tui_min.py update
    python3 tui_min.py uninstall

Flow the port is designed for: clone repo -> run `python3 tui_min.py` ->
choose ONE of the three -> **restart Steam** -> press **Play on the ORIGINAL
Crosshair X (appid 1366800)** in the Steam library. No separate `Crosshair X
(Linux)` shortcut is needed.

1. **Install** - checks python3/node/npm/bash; refuses if Steam is running;
   `./install.sh` builds `app/` from a purchased Steam Crosshair X (no
   bundled code, no DRM/licensing change); writes `app/steam_appid.txt`
   (1366800); then wires Steam's Launch Options for appid 1366800 with
   `linux/tools/steam_launch_options.py --redirect`: Launch Options become
   `"<repo>/linux/tools/steam_redirect.sh" %command%`. The wrapper IGNORES the
   Proton/original-exe command and execs the port, so **Proton can stay
   enabled**; an existing mangohud/gamescope wrapper is preserved. Steam must
   be CLOSED: the tool refuses while Steam runs, makes a timestamped backup,
   writes atomically, records the original value once, verifies, and `--remove`
   restores it. Verified live on the author's Steam (Play -> Electron port).
2. **Update** - `git pull --ff-only` + rebuild `app/` + `patches/apply.py
   --check` (honest drift/missing). Restart Steam, press original Play.
3. **Uninstall** - removes ONLY port artifacts (`app/`, `steam_appid.txt`,
   `__pycache__`, XDG autostart, non-Steam `Crosshair X (Linux)`, and our
   LaunchOptions for appid 1366800 if Steam is closed). Does NOT delete
   the original Crosshair X, Steam, or user data, or this repo; not a DRM change.

Steam Playtime: pressing Play on appid 1366800 (with our launch options)
counts under the original Crosshair X; a separate non-Steam shortcut wouldn't
merge. `--install` (plain launcher, no `%command%`) is deprecated: Steam with
Proton ignored it; use `--redirect`, which is what `tui_min.py` installs. Steamworks (achievements/Workshop/stats) is a SEPARATE optional step:
the `@centerpoint-gaming/steamworks.js` shim is a transparent passthrough
"cable" to the real MIT Linux napi-rs binding (see
linux/shims/@centerpoint-gaming/steamworks.js + linux/tools/steamworks_linux.sh),
NOT a fake and NOT a DRM bypass. Three-option UX does NOT imply achievements
work; real Steam + appid + ownership + app-level + Steamworks definitions + 
verification are required. No guarantees.

Manual equivalent of the launch-options wiring (if Steam refuses/is running):

    python3 linux/tools/steam_launch_options.py --show|--install|--remove|--dry-run

'`%command%`' must NOT be appended: `steam-launch.sh` execs the port and never
calls the original `CrosshairX.exe`. Disable Proton/Steam Play for this app
if Steam tries to launch the Windows exe via Proton instead. Verify by
pressing Play after restarting Steam. NO Steam config edited while running.


WHAT HAD TO CHANGE
------------------

Six patches to the out/main/index.js bundle.

    0001  "Requires Windows 10/11" gate at startup          WORKS
    0002  path separator in the profiles directory           WORKS
    0003  exe name parsing from a process path              PARTIALLY WORKS
    0004  icon format .ico to .png on Linux                  WORKS
    0005  forbid dragging and resizing the overlay          PARTIALLY WORKS
    0006  re-apply overlay click-through on show            PARTIALLY WORKS

No patch rewrites application logic. Each touches a single line and comes with a
description of why. The full breakdown is in patches/.

Why patches and not a forked bundle: out/main/index.js is minified and
obfuscated, it cannot be rebuilt and it cannot be read. A hand-edited bundle is
lost on every update, so each change is expressed as an exact string
replacement, applied by a script, and revertible.


WINDOWS MODULES THAT HAD TO BE REPLACED
---------------------------------------

The application requires ten native Windows modules. All are replaced by stubs
that log every call, so the log shows exactly what a complete port would need to
implement.

    koffi                            FFI into kernel32.dll, user32.dll, advapi32.dll
    wineventjs                       active window, process list (core of detection)
    wininputjs                       global keyboard and mouse hook
    xinputjs, ds5js, node-hid        gamepads
    cpgwinrt                         WinRT, Windows Gaming Bar extension
    winreg                           registry: MachineGuid, Steam path, autostart
    discordjs                        Discord Rich Presence
    @centerpoint-gaming/steamworks.js   Steamworks

Details and the API surface are in linux/shims/_base/index.js.


CUSTOM CURSORS
--------------

The application can replace the system cursor with a custom image. On Windows it
does that through `SetSystemCursor`, which needs FFI. Without FFI the feature is
inert: the file is written and nothing happens.

`linux/cursor-adapter/` makes it work. It does not patch the application and
does not intercept any call. It watches what the application writes, converts
the files into a cursor theme, and hands that theme to the compositor — which is
the only route available, because on Wayland the cursor belongs to the compositor
and a client cannot replace it directly.

    pick a cursor in the interface
      the application writes ~/.config/CrosshairX/CustomCursors/custom-cursor-<id>.cur
      the adapter converts those into an Xcursor theme and applies it

    reset it in the same interface
      the application clears its store but leaves the files behind
      the adapter restores the theme that was active before

That asymmetry is why the trigger is the store file rather than the files: a
reset deletes nothing, so watching the directory cannot see it.

The adapter covers all 17 cursor states the application offers, and writes every
alias a compositor may ask for — Hyprland requests `col-resize` and `row-resize`
rather than `ew-resize`/`ns-resize`, and picks a resize cursor by which border
edge or corner the pointer is over, so `left_side`, `top_left_corner` and the
rest have to exist too.

Build and use:

    cd linux/cursor-adapter
    go build -o ~/.local/bin/crosshairx-cursor-adapter .
    crosshairx-cursor-adapter watch     follow the application

Standard library only, builds offline. Verified on Hyprland: applying 17 states
produced 75 cursor names, applying one produced 5 with the rest inherited, and a
reset restored the previous theme. See linux/cursor-adapter/README.md, including
how to verify cursor names with the built-in colour probe.

One conflict to know about: if `mousex-adapter.service` is active it also writes
the cursor theme, and the two will overwrite each other. Run one or the other.

MouseX work is **paused**: mousex-adapter / mousex-* cursor tooling is not being
developed further in this port right now; the port's own cursor adapter
(linux/cursor-adapter) is the supported path. Nothing was removed.


OVERLAY AND COMPOSITORS
-----------------------

A transparent window above everything is the compositor's job, not the
application's. Electron cannot do it across all workspaces. Configurations for
Hyprland, Sway, KDE and niri, plus an analysis for GNOME, are in
compositor/README.md.

Only Hyprland is verified. The others are written from documentation and were not
tested on live systems, and the table there says so explicitly.


HONEST LIMITATIONS
------------------

Steamworks does not work yet. The original @centerpoint-gaming/steamworks.js
is MIT-licensed, napi-rs, Linux-capable (x86_64-unknown-linux-gnu) with source
at github.com/Centerpoint-Gaming/steamworks.js (it is NOT sourceless); the
shipped Crosshair X contains only a win64 build + steam_api64.dll. Making it
work on Linux would require a built Linux binding + libsteam_api.so + appid +
Steam + ownership + real Steamworks calls - NOT a patch around it and NOT
faking. Workshop, achievements and statistics are currently unavailable; the
port stubs @centerpoint-gaming/steamworks.js. No DRM/licensing bypass.

Game detection does not work. The application reads the Steam path from the
Windows registry, and the games database holds Windows process names.

A custom cursor replaces the pointer over the whole desktop, not just inside the
application. That is inherent: the cursor is compositor state, so there is no
version of this that scopes it to one window.

Launch goes through XWayland. On native Wayland Electron cannot make a
transparent window click-through. That is NOT POSSIBLE ON THIS DISPLAY SERVER,
not an unfinished feature.

Details are in STATUS.md.


WHAT THIS PORT DOES NOT DO
--------------------------

  - bypassing Steam DRM or licensing
  - modifying game files or their memory
  - injecting code into processes
  - bypassing anti-cheat
  - faking Steam achievements

What is ported is the application, a shell around a crosshair. Third-party games
are untouched.


LICENCE AND DISTRIBUTION
-------------------------

Crosshair X itself is the property of CenterPoint Gaming. This archive contains
only the changes, tools and documentation created for the port.

The port-authored code in this repository is licensed under the GNU General
Public License v3.0 or later (GPL-3.0-or-later; see LICENSE): freedom to
use, copy, modify, merge, publish, distribute and sell it, keeping notices,
providing corresponding source to recipients, licensing combined works under
the GPL, and adding no further restrictions; provided "as is" without warranty. This does not grant any rights in Crosshair X itself, which remains
subject to its own licence; a copy of Crosshair X (Steam)
is required and its terms apply. The author offers CenterPoint Gaming separate
permission to incorporate this port into the official Crosshair X, including
the proprietary Steam release; see LICENSE and
CENTERPOINT-GAMING-LICENSE.md. In case CenterPoint Gaming decides to take
this port as a basis for an official Crosshair X release for Linux on Steam,
the port-authored code is provided to it WITHOUT OBLIGATIONS (no
GPL/source-sharing requirement, no notices, no reciprocity, no royalty); see
CENTERPOINT-GAMING-LICENSE.md. This does not grant any rights in Crosshair X
itself or waive its license terms.
