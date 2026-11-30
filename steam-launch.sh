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
exec "$HERE/run.sh" "$@"
