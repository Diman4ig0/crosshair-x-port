#!/usr/bin/env bash
# Launch the Crosshair X port on Linux.
#
# The Chromium sandbox is not disabled here: the system allows unprivileged user
# namespaces (kernel.unprivileged_userns_clone=1) and Electron 31 runs with it
# normally. Early launches needed --no-sandbox, but that masked a different
# problem rather than being a real requirement.
#
# Flags:
#   --ozone-platform=x11  mandatory, see below
#
# Why XWayland rather than native Wayland:
#   The crosshair overlay is a transparent window above games. Electron cannot
#   make a transparent window click-through on native Wayland: setIgnoreMouseEvents()
#   and skipTaskbar do not work there. Measurements on Hyprland 0.56:
#     native Wayland  overlay 425x481 at (1066,598), which is not the monitor
#                      bounds, and it shows up as an ordinary window;
#     XWayland         overlay 960x540 at (480,270), which is exactly centred on
#                      the 1920x1080 monitor bounds.
#   The tray icon also renders correctly only through the X11 backend.
#   On Windows and on plain X11 this flag is neither needed nor wanted.
#   Disable with: CROSSHAIR_X_NATIVE_WAYLAND=1

set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/app"
ELECTRON="$APP_DIR/node_modules/.bin/electron"

if [[ ! -x "$ELECTRON" ]]; then
  echo "Error: Electron is not installed in $APP_DIR/node_modules" >&2
  echo "Run: cd '$APP_DIR' && npm install" >&2
  exit 1
fi

# The application reads and writes its configuration in userData, which on Linux
# is ~/.config/Crosshair X. Electron computes the path itself, but it is worth
# showing which one will be used, otherwise it is unclear where the settings
# came from.
USER_DATA_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/Crosshair X"

echo "Crosshair X - Linux port (Hyprland/Wayland)"
echo "  config: $USER_DATA_DIR"
echo "  profiles: $USER_DATA_DIR/profiles"

cd "$APP_DIR"

# Another instance already running? The application holds a single instance lock
# (requestSingleInstanceLock), so a new process gets refused and EXITS
# IMMEDIATELY. Without this message that looks like "Steam does not launch it".
#
# Consequence for Steam: if the port is started by hand and then Play is pressed
# in Steam, the new process closes silently. And the other way round, if it was
# started from Steam, the Stop button will not close an instance opened by hand
# earlier, because Steam did not launch it. So the warning says what to do rather
# than just stating the fact.
if pgrep -f "$APP_DIR/node_modules/electron/dist/electron" >/dev/null 2>&1; then
  echo "  WARNING: Crosshair X is already running outside Steam."
  echo "    The new instance will close now, the application holds a single"
  echo "    instance lock. Close the open window and start again."
fi

ARGS=()

if [[ -z "${CROSSHAIR_X_NATIVE_WAYLAND:-}" ]]; then
  ARGS+=(--ozone-platform=x11)
fi

# Sandbox.
#
# Enabled by default: the renderer needs isolation because the application loads
# remote content from the community (crosshair models arrive as SVG strings) and
# the renderer has innerHTML insertion points. Details in docs/SECURITY.md.
#
# Launching from Steam used to crash fatally, from a terminal it did not:
#   FATAL:zygote_host_impl_linux.cc(201)] Check failed: . : Invalid argument (22)
#   ... electron exited with signal SIGTRAP
# EINVAL (22) is a syscall error while setting up the zygote sandbox.
#
# The Steam process was compared with a normal launch and no differences turned
# up in limits, NoNewPrivs/Seccomp/CapEff, namespaces, the environment from
# /proc/<pid>/environ, LD_LIBRARY_PATH, or the overlay in LD_PRELOAD. The full
# list is in docs/SECURITY.md, section 2.
#
# The crash stopped reproducing after clearing the Steam overlay out of
# LD_PRELOAD in steam-launch.sh, but there is no way to connect those two facts:
# there was one successful launch with the sandbox and two crashes. So the
# sandbox is enabled, and the workaround is kept for the case where it returns.
#
# --no-sandbox does not fix isolation, it removes it. Enable deliberately:
#   CROSSHAIR_X_NO_SANDBOX=1 ./run.sh
if [[ -n "${CROSSHAIR_X_NO_SANDBOX:-}" ]]; then
  ARGS+=(--no-sandbox)
  echo "  WARNING: sandbox disabled by CROSSHAIR_X_NO_SANDBOX"
fi

if [[ -n "${CROSSHAIR_X_DEBUG:-}" ]]; then
  echo "  debug port: $CROSSHAIR_X_DEBUG"
  ARGS+=(--remote-debugging-port="$CROSSHAIR_X_DEBUG")
fi

# Stopping the rendering of an occluded window.
#
# The symptom this addresses: the overlay is visible when an ordinary window sits
# on top of it, and disappears once the occlusion becomes total (borderless or
# fullscreen). The window still draws the crosshair inside itself, verified with
# a screenshot through CDP. So Chromium simply stops handing frames to a window it
# considers fully occluded.
#
# Chromium flags:
#   --disable-backgrounding-occluded-windows  do not treat the window as occluded
#       and do not drop its frame rate;
#   --disable-renderer-backgrounding  do not slow the renderer in an inactive window.
#
# The flags are still behind an environment variable because it is not confirmed
# that they solve the problem: see docs/STATUS.md. Make permanent with
# CROSSHAIR_X_NO_THROTTLE=1
if [[ -n "${CROSSHAIR_X_NO_THROTTLE:-}" ]]; then
  echo "  disabling occluded window throttling"
  ARGS+=(--disable-backgrounding-occluded-windows --disable-renderer-backgrounding)
fi

# Launch diagnostics.
#
# Why this exists. The application starts reliably from a terminal and used to
# crash from Steam with
# FATAL:zygote_host_impl_linux.cc(201) Check failed: . : Invalid argument (22).
# Investigating has to be done blind: Steam launches the process through
# fork/exec, and its environment cannot be inspected from outside, because the
# process dies before it is visible.
#
# So the launcher writes out what it can see: environment variables, limits and
# process flags from /proc/self/status. Comparing two such files, a Steam launch
# and a terminal launch, shows the difference that triggers the crash.
#
# The file is rewritten on every launch and is about 4 KB. It changes nothing in
# the application behaviour.
DIAG_DIR="${XDG_RUNTIME_DIR:-/tmp}/crosshair-x-diag"
mkdir -p "$DIAG_DIR" 2>/dev/null || true
if [[ -d "$DIAG_DIR" ]]; then
  {
    echo "=== time: $(date --iso-8601=seconds 2>/dev/null || date) ==="
    echo "=== pid=$$ ppid=$PPID ==="
    echo
    echo "=== environment (sorted) ==="
    env | sort
    echo
    echo "=== limits ==="
    ulimit -a
    echo
    echo "=== process flags ==="
    grep -E "^(NoNewPrivs|Seccomp|Seccomp_filters|Threads|Uid|Gid|CapEff|CapBnd)" /proc/self/status 2>/dev/null
    echo
    echo "=== process root ==="
    readlink /proc/self/root
    readlink /proc/self/ns/mnt 2>/dev/null && echo "(ns/mnt)"
    readlink /proc/self/ns/pid 2>/dev/null && echo "(ns/pid)"
    readlink /proc/self/ns/user 2>/dev/null && echo "(ns/user)"
  } > "$DIAG_DIR/launch-$$.txt" 2>&1
  ln -sfn "launch-$$.txt" "$DIAG_DIR/latest.txt" 2>/dev/null || true
fi

# Positioning the overlay above other windows.
#
# THIS IS NOT HERE, deliberately. A transparent window on Linux stays
# _NET_WM_WINDOW_TYPE_NORMAL, so "above everything" is the compositor's job. In
# Hyprland the window rule from compositor/hyprland/ does it: pin above
# fullscreen windows, float, no_focus.
#
# What is not here: moving the overlay to a special layer from the dispatcher.
# That approach existed, but it printed success without moving the window. The
# focus false parameter, which cancels the focus grab when a special layer is
# shown, is unavailable in this Hyprland 0.56 Lua config: hl.workspace_rule
# answers "unknown field 'focus'", hl.keyword is absent, and
# hl.dsp.window.move() accepts the parameter but does nothing to the overlay
# window, it returns ok and the window stays put. So the approach was removed
# rather than kept as something that looks like it works.

exec "$ELECTRON" . "${ARGS[@]}"