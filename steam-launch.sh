#!/usr/bin/env bash
# Launch the Crosshair X port from Steam.
#
# The difference from run.sh: it sets SteamAppId/SteamGameId, without which
# Steamworks does not initialise. Steam passes these variables to an application
# automatically, so a normal launch through run.sh always gives
# "Failed to init Steam API".
#
# While the steamworks.js stub returns nothing, the Steam functions in the
# application will not work. That is NOT IMPLEMENTED YET. The variables are
# needed so the application stops deciding that Steam is not running, and so a
# real steamworks.js can be connected later without touching the bundle.
#
# Installing in Steam:
#   Games -> Add a Non-Steam Game -> Browse -> pick this file
#   Properties -> General -> Name:  Crosshair X
#   Properties -> Shortcuts -> Advanced -> Steam App ID: 1366800
#
# Why Steam App ID 1366800: that is the AppID of the real Crosshair X. It is
# needed so the application sees the correct manifest and so the two versions do
# not get confused.
#
# After this, it is better to hide the original application (the Windows .exe,
# which does not run on Linux) from the library: Manage -> Properties ->
# Custom -> untick "Keep in Steam Library". The installation itself stays in
# place, Steam will not remove it.

set -euo pipefail

export SteamAppId=1366800
export SteamGameId=1366800

# Optional REAL Steamworks on Linux (never a fake; no DRM/licensing bypass).
# If a real @centerpoint-gaming/steamworks.js Linux binding is available, use
# it. Either vendor it at <port>/linux/shims/@centerpoint-gaming/steamworks.js/real
# (see linux/tools/steamworks_linux.sh -> built steamworksjs.linux-x64-gnu.node +
# libsteam_api.so), or point CROSSHAIR_X_STEAMWORKS_JS at it. libsteam_api.so
# is put on LD_LIBRARY_PATH. Without it, the shim honestly returns null.
SW_SHIM="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/linux/shims/@centerpoint-gaming/steamworks.js"
SW_REAL="${CROSSHAIR_X_STEAMWORKS_JS:-$SW_SHIM/real}"
if [[ -z "${CROSSHAIR_X_STEAMWORKS_JS:-}" && -d "$SW_SHIM/real" ]]; then SW_REAL="$SW_SHIM/real"; fi
if [[ -f "$SW_REAL/index.js" || -d "$SW_REAL" ]]; then
  export CROSSHAIR_X_STEAMWORKS_JS="$SW_REAL"
  # find libsteam_api.so next to the native binding
  for d in "$SW_REAL/dist/linux64" "$SW_REAL"; do
    if [[ -f "$d/libsteam_api.so" ]]; then export LD_LIBRARY_PATH="$d${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"; break; fi
  done
fi

# Clear the Steam overlay out of LD_PRELOAD.
#
# Steam launches applications by preloading its overlay:
#   /home/<user>/.local/share/Steam/ubuntu12_64/gameoverlayrenderer.so
#   /home/<user>/.local/share/Steam/ubuntu12_32/gameoverlayrenderer.so
#
# For an ordinary game that is needed, the overlay draws the FPS counter. For an
# Electron application it is harmful for two reasons, both visible in the Steam
# logs:
#
#   1) ld.so prints errors on every launch, because Steam preloads both
#      bitnesses and the 32-bit library does not load into a 64-bit process:
#        ERROR: ld.so: object '.../ubuntu12_32/gameoverlayrenderer.so' from
#        LD_PRELOAD cannot be preloaded (wrong ELF class: ELFCLASS32)
#   2) the overlay injects itself into the Electron process and hangs Steam on
#      exit, the window stops responding. This is the only version consistent
#      with the log: Electron itself terminates cleanly ("Menu window on
#      closed!", then Steam removes the process), so what hangs is not our code
#      but the overlay code on the way out.
#
# Only paths inside ~/.local/share/Steam are removed. Anything else in
# LD_PRELOAD, such as a user variable, is preserved. Remaining entries are
# printed at launch.

if [[ -n "${LD_PRELOAD:-}" ]]; then
  KEPT=""
  REMOVED=""
  IFS=':' read -ra _PRE <<< "$LD_PRELOAD"
  for entry in "${_PRE[@]}"; do
    if [[ "$entry" == *".local/share/Steam/"* ]]; then
      REMOVED="${REMOVED}${REMOVED:+, }$(basename "$entry")"
    elif [[ -n "$entry" ]]; then
      KEPT="${KEPT}${KEPT:+, }$entry"
    fi
  done
  if [[ -n "$REMOVED" ]]; then
    echo "  Steam overlay removed from LD_PRELOAD: $REMOVED"
  fi
  if [[ -n "$KEPT" ]]; then
    export LD_PRELOAD="$KEPT"
    echo "  other LD_PRELOAD entries kept: $KEPT"
  else
    unset LD_PRELOAD
  fi
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# SYMPTOM WORKAROUND for MangoWM + DMS keyboard-state bug: after Crosshair X
# registers its tray icon, emulate RMB on it (`dms ipc call tray menu`). No-op
# unless dms + MangoWM detected; harmless otherwise. Does NOT patch Crosshair X.
if [[ -x "$HERE/linux/tools/dms_tray_recover.sh" ]]; then
  ( "$HERE/linux/tools/dms_tray_recover.sh" ) >/dev/null 2>&1 &
fi

exec "$HERE/run.sh" "$@"
