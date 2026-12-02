#!/usr/bin/env bash
# key_trace.sh — log where key presses go on ALL layers we can observe.
#
# Usage:
#   linux/tools/key_trace.sh [SECONDS] [OUTPUT_LOG]
#
# Run it, then spam keys in whatever app you care about (kitty/opencode, the
# browser, Crosshair X, ...) for SECONDS seconds. It captures, in parallel,
# into one timestamped log:
#
#   [kernel]  libinput debug-events            KEYBOARD_KEY (which /dev/input, pressed/released)
#   [x11-root] xinput test-xi2 --root          RawKeyPress/RawKeyRelease + KeyPress/KeyRelease + target window
#   [x11-win]  xinput test-xi2 <window-id>     per-window delivery for every XWayland window
#   [x11-focus]snapshot of _NET_CLIENT_LIST + _NET_ACTIVE_WINDOW + per-window _NET_WM_STATE/focus
#
# At the end it prints a short summary. kitty/opencode (native Wayland) are NOT
# XWayland clients, so [x11-*] cannot see keys delivered to native-Wayland apps;
# [kernel] always sees key presses. MangoWM/Wayland focus rules are NOT visible
# here — run `mango -p` and check compositor logs separately. Nothing is sent;
# read-only. No grabbing by THIS script. (libinput prints *** for keycodes
# unless run as root; `f0z` is in `input`. Use pkexec if [kernel] is empty.)
set -uo pipefail

SECONDS_DURATION="${1:-10}"
OUT="${2:-/tmp/key_trace.log}"
: > "$OUT"

have() { command -v "$1" >/dev/null 2>&1; }

log() { printf '%s %s\n' "$(date +%H:%M:%S.%N 2>/dev/null || date +%H:%M:%S)" "$*" >> "$OUT"; }

PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null; done; }
trap cleanup EXIT INT TERM

echo "key_trace: capturing ${SECONDS_DURATION}s -> $OUT"
echo "key_trace: SPAM KEYS NOW in any window"

# ---- snapshot X11 windows (XWayland only) ----
{
  echo "=== snapshot _NET_CLIENT_LIST ==="
  xprop -root _NET_CLIENT_LIST 2>/dev/null || echo "xprop none"
  echo "=== snapshot _NET_ACTIVE_WINDOW ==="
  xprop -root _NET_ACTIVE_WINDOW 2>/dev/null || echo "none"
  for id in $(xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -oE '0x[0-9a-f]+'); do
    echo "--- window $id"
    xprop -id "$id" _NET_WM_NAME WM_NAME WM_CLASS _NET_WM_STATE _NET_WM_WINDOW_TYPE WM_HINTS 2>/dev/null || true
  done
} >> "$OUT" 2>&1

# ---- [kernel] libinput ----
if have libinput; then
  if [ "$(id -u)" = 0 ]; then
    libinput debug-events >> "$OUT" 2>&1 &
    PIDS+=($!)
  elif have pkexec; then
    pkexec libinput debug-events >> "$OUT" 2>&1 &
    PIDS+=($!)
  else
    echo "[kernel] need root for libinput (pkexec/sudo); rerun as root if empty" >> "$OUT"
  fi
else
  echo "[kernel] libinput not installed" >> "$OUT"
fi

# ---- [x11-root] raw + regular key events with target windows ----
if have xinput; then
  xinput test-xi2 --root >> "$OUT" 2>&1 &
  PIDS+=($!)
  # ---- [x11-win] per-window XWayland delivery ----
  for id in $(xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -oE '0x[0-9a-f]+'); do
    xinput test-xi2 "$id" >> "$OUT" 2>&1 &
    PIDS+=($!)
  done
else
  echo "[x11] xinput not installed" >> "$OUT"
fi

sleep "$SECONDS_DURATION"
cleanup
sleep 0.5  # let children flush before summarizing

# ---- summary ----
{
  echo "=== SUMMARY (window targets seen on x11-root) ==="
  echo "raw key events: $(grep -cE 'RawKey(Press|Release)' "$OUT" 2>/dev/null || echo 0)"
  echo "regular key events: $(grep -cE 'EVENT type 2 \(KeyPress\)|EVENT type 3 \(KeyRelease\)' "$OUT" 2>/dev/null || echo 0)"
  echo "kernel keyboard key events: $(grep -c 'KEYBOARD_KEY' "$OUT" 2>/dev/null || echo 0)"
  echo "--- distinct target windows (from 'windows:' lines on key events) ---"
  grep -A8 -E 'RawKey(Press|Release)|EVENT type [23]' "$OUT" 2>/dev/null | grep 'windows:' | sed 's/^[[:space:]]*//' | sort -u || echo none
  echo "--- note: native Wayland apps (kitty/opencode) are not XWayland clients; kernel [libinput] is authoritative for key press, X11 layer for delivery to XWayland; MangoWM not visible here."
} | tee -a "$OUT"

echo "key_trace: done -> $OUT"
