CROSSHAIR X 15.5.6 PORT ANALYSIS
===============================

Source: resources/app.asar from Steam, AppID 1366800, build 15.5.6.
Main process bundle: 13 668 lines, 962 KB, obfuscated (6 258 local identifiers of
the _0x… form).

This document replaces an earlier analysis of version 4.8.0 from the public
repository. The difference is fundamental: the GitHub repository is 11 major
versions behind and contains no src/ directory at all, so the only source for a
port is the Steam distribution.


DISTRIBUTION STRUCTURE
----------------------

out/renderer/
  50.8 MB, 637 files. Fully portable. A built Vite bundle, platform independent,
  loads as-is.

out/main/CrosshairWindow/
  about 33 KB, 6 files. Fully portable. Plain browser JS, readable without
  deobfuscation.

out/main/GameDetection/known_games.json
  1.3 MB. Data only. Holds Windows process names.

out/main/index.js
  962 KB. The main process. All platform specific logic is here.

community-backup/
  Crosshair presets. Fully portable. JSON format, nothing platform specific.

The portability boundary runs through the main process: the frontend does not care
about Linux, while out/main/index.js is Win32 all the way down.


PLATFORM INDEPENDENT DEPENDENCIES
---------------------------------

out/main/index.js has 62 unique require() calls, of which these are cross
platform:

  electron, electron-store, electron-window-state, @electron-toolkit/utils,
  @sentry/electron/main, axios, express, express-interceptor, ws, jimp,
  image-size, uuid, systeminformation, os-name, node-ipc, adm-zip, archiver,
  atomically, base64url, electron-alert, temp

Not one of them had to be changed. `temp` was absent from the original list and
was needed for workshop downloads, so it was added.


WINDOWS BINDING POINTS
----------------------

1. OS version gate, NotWindows10

    static ["isUserRunningWindows10"]() {
      const [rel, ] = os.release().split(".");
      return rel === "10" || os.version().includes("Windows 10") || ...
    }

On Linux os.release() returns 6.x-... and os.version() contains no Windows
string. The check is always false, the application shows the blocking
not-windows-10.html window and never reaches the UI.

Patch 0001 keeps the check itself and restricts its scope to Windows. The check
ought to become a "required platform" declaration, otherwise its logic will drift
out of sync on every update.

2. Path separators

Two places build paths by concatenating with a backslash:

    return app.getPath("userData") + "\\" + PROFILE_DIR + "\\";   // profiles
    const name = processPath.split("\\").pop() || processPath;     // exe name

The first produces /home/<user>/.config/Crosshair X\profiles\ on Linux, a
directory that does not exist, so readdirSync throws ENOENT and the profile count
is always zero. The second returns the whole path instead of cs2 for /usr/bin/cs2.

Patches 0002 and 0003 replace them with path.join and path.basename.

3. Icon format

    const icon = getResourcePath("/logo.ico");
    new Tray(nativeImage.createFromPath(icon))

logo.ico is a container with 9 size variants. The 16 to 192 pixel variants are
stored as BMP and only the 256x256 one as PNG. Electron on Linux cannot read such
a file: nativeImage.createFromPath() returns an empty image (isEmpty() === true,
size 0x0), so the tray shows a placeholder instead of the logo.

The tool linux/tools/ico2png.py extracts the PNG variant, and patch 0004 picks
the format per platform.

4. Overlay window

    { title: "__CROSSHAIR_OVERLAY", skipTaskbar: true, transparent: true,
      frame: false, alwaysOnTop: true, show: false, minimizable: false,
      focusable: false }
    window.setIgnoreMouseEvents(true)
    window.setAlwaysOnTop(true, "screen-saver")

On Windows all of this works. On Linux there are three failures:

  - skipTaskbar does not become _NET_WM_STATE_SKIP_TASKBAR
  - type: "toolbar" is ignored (verified), the window stays
    _NET_WM_WINDOW_TYPE_NORMAL and is visible in the taskbar as an ordinary one
  - setIgnoreMouseEvents loses the X11 input region when the window is shown again

Patches 0005 and 0006 add movable: false, resizable: false, and a re-application
of setIgnoreMouseEvents in the show handler.

Native Wayland is unusable for this window in principle: Electron cannot set an
input region on Wayland. Hence the XWayland launch.

5. Windows registry, winreg

Three calls, all visible in the log:

  get("MachineGuid")
      user id in Sentry. A UUID from DataStore is used instead.
  get("SteamPath")
      locate the Steam installation. Empty, hence "Indexed 0 games".
  get("ModSdkMetadataDir")
      mod metadata. Empty.

The Steam path should come from steamapps/libraryfolders.vdf, key "path", rather
than from the registry.

6. Active window, wineventjs

onSystemForeground, getProcessList, isProcessRunning decide which game is on
screen, and therefore drive smart toggle and automatic profile switching.
Replacements:

  X11:     _NET_ACTIVE_WINDOW via Xlib
  Wayland: wlr-foreign-toplevel or XDG Activation, though without compositor
           support this is unavailable to an application in principle

7. Gaming Bar extension, cpgwinrt

packageManager.isPackageInstalled(EXTENSION_PACKAGE_NAME). The extension is part
of Windows. The stub correctly returns false, and the label is
NOT POSSIBLE ON THIS DISPLAY SERVER.

8. A note on the Steam endpoints

v15.5.6 talks to Sentry and to AWS API Gateway (CloudEvents, CustomImages,
ShareLinks). They may well be dead. Before sending a port to the developers it is
worth checking whether those addresses still respond, and making telemetry
opt-in, otherwise the first launch of a Linux port writes to Windows
infrastructure.


WHAT THE BUILD DOES NOT CONTAIN
-------------------------------

out/main/index.js contains no mention of Linux, X11 or Wayland. Support for other
platforms was never started: the platform checks are process.platform === "win32"
comparisons, of which the file has 8 in total, and all of them are incidental
(application icon, closing on macOS, platform report).

The port did not require rewriting the architecture. It required replacing ten
native modules and six lines in the bundle.


RECOMMENDATIONS FOR THE DEVELOPERS
----------------------------------

1. Separate the platform layer. wineventjs, winreg, koffi and the rest are used
   directly all over the main process. One interface such as
   Platform.detectActiveWindow() with Windows and Linux implementations would
   remove most of the porting work.

2. Read the Steam path from libraryfolders.vdf instead of the registry.

3. Do not rely on skipTaskbar and type on Linux. Either a layer-shell layer is
   needed, or honest XWayland support with documented limitations.

4. Replace string path building with the path module. Two lines, and they break
   profiles on the port.

5. Support the icon in PNG. The .ico does not transfer.

6. Make telemetry opt-in. As it stands, the port writes to Windows endpoints.
