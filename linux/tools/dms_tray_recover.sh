#!/usr/bin/env bash
# Workaround for a MangoWM + DMS (Dux Modular Shell) keyboard-state bug.
#
# On MangoWM with DMS, keyboard input can get stuck after launching an app;
# right-clicking ANY StatusNotifier tray icon (or restarting DMS) restores it.
# We can't fix DMS, so we emulate the right-click: after Crosshair X has
# registered its tray icon, call `dms ipc call tray menu <itemId>`.
#
# No-op unless: dms CLI present AND DMS running AND MangoWM session detected.
# Read-only w.r.t. Crosshair X; does NOT patch it; does NOT grab keyboard.
# Treat as a SYMPTOM workaround; harmless if it does nothing.
set -uo pipefail

APP_NAME="${CX_TRAY_NAME:-Crosshair X}"
TRAY_ITEM_ID="${CX_TRAY_ID:-}"           # e.g. chrome_status_icon_1::Crosshair X

have() { command -v "$1" >/dev/null 2>&1; }

is_mangowm() {
  case "${XDG_CURRENT_DESKTOP:-}${XDG_SESSION_DESKTOP:-}${DESKTOP_SESSION:-}" in
    *mango*|*Mango*) return 0 ;;
  esac
  pgrep -x mango >/dev/null 2>&1
}

dms_running() { pgrep -x dms >/dev/null 2>&1 || pgrep -f '/dms( |$)' >/dev/null 2>&1; }

main() {
  have dms || exit 0
  is_mangowm || exit 0
  dms_running || exit 0

  local id="$TRAY_ITEM_ID"
  if [ -z "$id" ]; then
    # find our registered StatusNotifierItem id from DMS tray list
    id="$(dms ipc call tray list 2>/dev/null \
          | grep -i "$APP_NAME" \
          | grep -oE '[^ ]+::[^ ]+' \
          | head -n1)"
  fi

  # wait briefly for registration
  local n=0
  while [ -z "$id" ] && [ "$n" -lt 20 ]; do
    sleep 0.25; n=$((n+1))
    id="$(dms ipc call tray list 2>/dev/null | grep -i "$APP_NAME" | grep -oE '[^ ]+::[^ ]+' | head -n1)"
  done

  if [ -n "$id" ]; then
    # emulate RIGHT-CLICK on the tray icon == open its context menu
    dms ipc call tray menu "$id" >/dev/null 2>&1 || true
  else
    # still nudge DMS to re-register tray; last-resort restart is opt-in
    if [ "${CX_DMS_RESTART:-0}" = "1" ]; then dms restart >/dev/null 2>&1 || true; fi
  fi
}

main "$@"
