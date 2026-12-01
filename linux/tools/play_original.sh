#!/usr/bin/env bash
# Make pressing Play on the ORIGINAL Crosshair X (appid 1366800) launch THIS
# port instead of the original Windows build. Read-only w.r.t. Steam; it PRINTS
# the exact steps and does NOT edit Steam files, does NOT disable DRM, does NOT
# bypass licensing, does NOT add a separate non-Steam duplicate.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
LAUNCH="$ROOT/steam-launch.sh"
APP="$ROOT/app"

echo "Crosshair X Linux port - press Play on ORIGINAL appid 1366800"
echo
# verify launcher + build (honest; do not proceed to tell user 'done' if missing)
[[ -f "$LAUNCH" ]] || { echo "ERROR: $LAUNCH missing" >&2; exit 1; }
[[ -x "$LAUNCH" ]] || chmod +x "$LAUNCH" || { echo "ERROR: cannot chmod $LAUNCH" >&2; exit 1; }
if [[ ! -x "$APP/node_modules/.bin/electron" ]]; then
  echo "WARNING: app not built. Run Install first (./install.sh / tui_min Install)." >&2
fi

# steam_appid.txt for anything reading it; app itself passes 1366800. NOT patching.
if [[ -d "$APP" ]]; then
  printf '1366800\n' > "$APP/steam_appid.txt"
  echo "wrote $APP/steam_appid.txt (1366800; not patching Steam/steam_api64.dll)"
fi

cat <<TXT

Press Play on ORIGINAL Crosshair X (appid 1366800), not a separate 'Crosshair X (Linux)':

  1) Steam -> ORIGINAL Crosshair X -> Properties -> General -> LAUNCH OPTIONS.
  2) Set launch options to REPLACE %command% (do not append), exactly:

         "$LAUNCH"

     (leave %command% OUT so the original Windows CrosshairX.exe is NOT launched;
      steam-launch.sh execs the Linux port; it does not call %command%).
  3) If Steam Play/Proton is enabled for Crosshair X, disable it for this app
     or choose Steam Linux Runtime / no compatibility tool, so Steam does not
     try to run the original Windows exe via Proton INSTEAD of your launch
     options. (Exact UI depends on your Steam version; verify.)
  4) REMOVE/HIDE a separate non-Steam 'Crosshair X (Linux)' shortcut so you
     have ONE Play button on appid 1366800 (hide original Windows entry is
     optional but then you can't press original Play; DON'T delete it if you
     want original Play -> replace launch options instead).
     Hide original Windows entry is NOT what you want here.
  5) CLOSE/RESTART Steam, then press PLAY on original Crosshair X.

Already set for you: SteamAppId=SteamGameId=1366800 (steam-launch.sh);
appid 1366800. NOT editing your Steam config; NOT disabling DRM; NOT bypassing
licensing. steam-launch.sh clears Steam overlay LD_PRELOAD (Electron) only.

Playtime: pressing Play on appid 1366800 + replaced command lets Steam count
under original Crosshair X; separate non-Steam would count separately.
Steamworks (achievements/Workshop): separate; real Linux steamworks.js +
libsteam_api.so + appid + ownership + real calls; NOT faked; NOT guaranteed.
TXT
