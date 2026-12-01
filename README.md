CROSSHAIR X 15.5.6 — LINUX PORT
==============================

A port of Crosshair X 15.5.6 to Linux. Its purpose is to show which parts of the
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
  - an installer that unpacks the asar from the user's own Steam copy
  - compositor configurations
  - tools and documentation

Not included:
  - the unpacked out/ directory (50 MB of your code)
  - node_modules/
  - screenshots or binary files from the application
  - DRM, Steamworks, Steam licensing
  - anything that circumvents Steam restrictions

The reason is simple: there is no need to forward your own code into other
repositories, and a delta is enough to accept a port. The installer builds the
port from the copy the user already has in Steam.


QUICK START
-----------

    ./install.sh                  # finds app.asar in the Steam libraries and builds
    ./run.sh                      # launch

or use the terminal UI (Python 3 standard library only, no extra packages):

    python3 tui.py                # interactive TUI: convert / update / add to Steam
    python3 tui.py doctor         # read-only health check
    python3 tui.py --help         # scriptable CLI modes

See TUI below.

What install.sh does: unpacks app.asar, copies resources/, writes a package.json
without the Windows-only dependencies, installs the npm packages, applies the
patches, and extracts the tray icon. Steam files are left alone.

Requires Node.js 18+. The first launch takes about a minute because Electron is
downloaded.


LAYOUT
------

    install.sh                    build the port from a Steam copy
    tui.py                        terminal UI wrapping convert/update/non-Steam/patches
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
      PORT_ANALYSIS.md            analysis of v15.5.6 and the Windows binding points
      SECURITY.md                 security review of the port and of the original


TUI
---

`tui.py` (Python 3 standard library only; no `pip install`; the TUI itself opens
no network, but commands it runs such as `git pull` / `npm install` may) gives one menu for the operations people otherwise do by hand. Interactive
curses TUI by default; a numbered fallback menu when curses/a tty is absent;
and a scriptable CLI (`python3 tui.py --cli <command>`, `python3 tui.py
--help`).

* CONVERT - runs `./install.sh`, building `app/` from your own Steam copy of
  Crosshair X (finds `app.asar`, or `--asar PATH`). Needs Node.js 18+/npm.
* UPDATE - `git pull --ff-only` this port, rebuild `app/`, re-apply patches,
  then `patches/apply.py --check`. On a Crosshair X version bump, `app/` is
  re-unpacked and patches re-applied; if a patch anchor is lost the patch
  check reports DRIFT/MISSING honestly instead of pretending success.
* ADD/REMOVE NON-STEAM GAME - wraps `linux/tools/steam-shortcut.py`, which
  adds/removes a `Crosshair X (Linux)` shortcut running `steam-launch.sh`.
  Steam MUST BE CLOSED (Steam rewrites `shortcuts.vdf` on exit); the writer
  has a byte-for-byte round-trip safety check and makes `shortcuts.vdf.bak`.
  The app must be built first. Recommended: hide (not delete) the original
  Windows Crosshair X entry; add compositor rules (see compositor/). NOTE:
  Steamworks is NOT implemented; SteamAppId 1366800 only stops Crosshair X
  thinking Steam is absent.
* PATCHES - `check` (dry-run), `apply`, `revert` (apply.py; backup kept).
* LAUNCH - `run.sh`, or `steam-launch.sh` (`--from-steam`); detached, no
  hidden work.
* CURSOR ADAPTER - `go build` the Go cursor adapter (optional).
* AUTOSTART - XDG autostart at login via `linux/tools/autostart.py`
  (`--install`/`--remove`/`--show`/`--dry-run`; explicit; nothing silent;
  needs an XDG-autostart session; bare tiling WMs use compositor `exec`;
  app's own autostart still can't work since `winreg` is empty; not Steam).
* DOCTOR - read-only checks: python3/node/npm/git/go, your app.asar, built
  app, patch drift, Steam closed, existing shortcut, session; honest
  OK/MISS/unknown, no silent changes.

Appearance (reimplemented in raw curses, Python stdlib only, no new
dependency; UTF-8 box-drawing with ASCII fallback). Style inspired by
Charm Bubble Tea / Lip Gloss (rounded bordered panels, braille spinner,
smooth `━` progress, key-hint footer, adaptive colors) and Textual
(header/footer, scrollable panels, scrollbar); centered text; categorized
menu (BUILD / CONVERT, STEAM, PATCHES, RUN, CURSOR, AUTOSTART, DIAGNOSTICS); a color
scheme with `C_*` pairs (256-color when available); bordered centered modal
confirm. Operations show a live progress bar inside a bordered panel:
determinate where the total is known (install.sh 8 stages, patch count) and
indeterminate sweeping + spinner otherwise; counts come from real emitted
output, never faked; elapsed + live tail; q/Esc cancels a running operation;
completed output is shown in a scrollable bordered view.

What it does NOT do: bundle or ship Crosshair X, unpack anything from Steam
you don't own, bypass Steam DRM/licensing, hide actions, or change anything
without an explicit menu choice / CLI flag.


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

The application can replace the system cursor with your own image. On Windows it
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
Public License v3.0 or later (GPL-3.0-or-later; see LICENSE): you may freely
use, copy, modify, merge, publish, distribute and sell it, keeping notices,
providing corresponding source to recipients, licensing combined works under
the GPL, and adding no further restrictions; it is provided "as is" without
warranty. This does not grant any rights in Crosshair X itself, which remains
subject to its own licence; you need your own copy of Crosshair X (Steam) and
must comply with its terms. The author offers CenterPoint Gaming separate
permission to incorporate this port into the official Crosshair X, including
the proprietary Steam release; see LICENSE and
CENTERPOINT-GAMING-LICENSE.md. In case CenterPoint Gaming decides to take
this port as a basis for an official Crosshair X release for Linux on Steam,
the port-authored code is provided to it WITHOUT OBLIGATIONS (no
GPL/source-sharing requirement, no notices, no reciprocity, no royalty); see
CENTERPOINT-GAMING-LICENSE.md. This does not grant any rights in Crosshair X
itself or waive its license terms.
