#!/usr/bin/env bash
# Build the Linux port of Crosshair X from an installed copy of the application.
#
# What it does:
#   1. finds app.asar in the Steam library;
#   2. unpacks it into ./app.build.new (about 50 MB of application source);
#   3. copies resources/ next to the unpacked code;
#   4. writes package.json without the Windows dependencies;
#   5. installs the npm dependencies, including the Windows module stubs;
#   6. extracts the tray icon from .ico to .png;
#   7. verifies the staged tree, swaps it into ./app/ and keeps the old build
#      as a rollback until the new one (including patches) is ready.
#
# What it does NOT do, and why:
#   It does not touch Steam files. The original Windows build is needed as the
#   unpacking source and stays where it is, Steam will not see it.
#   It does not disable DRM or circumvent Steam licensing: no Steamworks
#   patches, no injection into a game process. Only the application is ported,
#   not a way around the restrictions.
#
# Usage:
#   ./install.sh                      search app.asar in the Steam libraries
#   ./install.sh /path/to/app.asar    explicit path

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HERE/app"
ASAR_LS="$HERE/docs/tools/asar_ls.py"

say() { printf '\n== %s\n' "$*"; }
die() { printf '\nError: %s\n' "$*" >&2; exit 1; }

# 1. Find app.asar
say "Looking for app.asar"

if [[ $# -ge 1 ]]; then
  ASAR="$1"
  [[ -f "$ASAR" ]] || die "file not found: $ASAR"
else
  ASAR=""
  CANDIDATES=()
  # Preferred: shared, robust discovery incl. separate Steam libraries.
  # (linux/tools/steam_path.py; read-only; no network.)
  if [[ -x "$(command -v python3)" && -f "$HERE/linux/tools/steam_path.py" ]]; then
    while IFS= read -r f; do
      [[ -n "$f" && -f "$f" ]] && CANDIDATES+=("$f")
    done < <(python3 "$HERE/linux/tools/steam_path.py" app-asar --quiet 2>/dev/null)
  fi
  # Fallback shell scanning (if python3/steam_path unavailable).
  if [[ ${#CANDIDATES[@]} -eq 0 ]]; then
    for root in "$HOME/.local/share/Steam" "$HOME/.local/share/Steam/steamapps" \
                "$HOME/.steam/steam" "$HOME/.steam/root" "$HOME/.steam/root/steamapps"; do
      [[ -d "$root" ]] || continue
      while IFS= read -r f; do CANDIDATES+=("$f"); done \
        < <(find "$root" -maxdepth 6 -path '*common/CrosshairX/resources/app.asar' 2>/dev/null)
    done
    for vdf in "$HOME/.steam/steam/libraryfolders.vdf" \
               "$HOME/.local/share/Steam/steamapps/libraryfolders.vdf"; do
      [[ -f "$vdf" ]] || continue
      while IFS= read -r lib; do
        [[ -d "$lib" ]] || continue
        while IFS= read -r f; do CANDIDATES+=("$f"); done \
          < <(find "$lib" -maxdepth 6 -path '*common/CrosshairX/resources/app.asar' 2>/dev/null)
      done < <(grep -oE '"path"[[:space:]]*"[^"]+"' "$vdf" | sed -E 's/.*"path"[[:space:]]*"([^"]+)".*/\1/' | sed 's/\\\\/\//g')
    done
  fi

  for c in "${CANDIDATES[@]:-}"; do
    [[ -n "$c" && -f "$c" ]] && { ASAR="$c"; break; }
  done
fi

[[ -n "$ASAR" ]] || die "app.asar not found. Start Steam at least once so it creates the libraries, or give the path explicitly: ./install.sh /path/to/app.asar"
echo "  found: $ASAR"

# app.asar lives in <install>/resources/app.asar, so the install directory is one
# level above resources/, not two. With two '..' GAME_DIR ended up in common/ and
# resources/ was not found.
GAME_DIR="$(cd "$(dirname "$ASAR")/.." && pwd)"
echo "  install directory: $GAME_DIR"

# 2. Unpack
# Build in a staging tree first. A failed extraction, npm install or icon step
# must never delete a previously working app/. The old app is moved aside only
# after the staged tree is complete and verified, and is restored on failure.
say "Unpacking app.asar into a staging build"
STAGE="$APP.build.new"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)-$$"
ROLLBACK="$APP.old-$STAMP"
trap 'rm -rf -- "$STAGE"' EXIT
rm -rf -- "$STAGE"
mkdir -p "$STAGE"

# Extract more than just out/. The main process bundle does
# require("../../config/environmentVariables/envVars.json"), so it expects
# app/config/... — without it the application crashes on load, before any window
# is created. The crosshair presets live in community-backup/ and are needed too.
for part in out config community-backup; do
  python3 "$ASAR_LS" extract "$ASAR" "$part" "$STAGE" 2>&1 | sed 's/^/  /'
done

# dllsForJavascriptError/ is skipped on purpose: those are Windows DLLs used for
# string decryption, useless on Linux and only taking up space.

# 3. Resources (splash, icons)
say "Copying resources/"
# Watch the nesting. The distribution layout is:
#   CrosshairX/resources/app.asar            <- the code source
#   CrosshairX/resources/resources/logo.ico  <- what the application needs
# The application resources are one level deeper than the directory holding the
# asar. In dev mode the application looks for them at <root>/resources, so the
# inner directory has to be copied, not the one with the asar in it. Otherwise
# the splash and the tray icon silently do not appear.
if [[ -d "$(dirname "$ASAR")/resources" ]]; then
  cp -r "$(dirname "$ASAR")/resources" "$STAGE/resources"
  echo "  from $(dirname "$ASAR")/resources"
elif [[ -d "$GAME_DIR/resources" ]]; then
  cp -r "$GAME_DIR/resources" "$STAGE/resources"
  echo "  from $GAME_DIR/resources (no inner directory)"
else
  die "resources directory not found, expected $(dirname "$ASAR")/resources"
fi
echo "  $(du -sh "$STAGE/resources" | cut -f1)"
[[ -f "$STAGE/resources/logo.ico" ]] || echo "  WARNING: logo.ico not found, the tray icon will be empty"

# 4. package.json
say "Writing package.json (without Windows dependencies)"
cat > "$STAGE/package.json" <<'JSON'
{
  "name": "crosshair-x",
  "productName": "Crosshair X",
  "version": "15.5.6",
  "description": "Crosshair X - Linux port",
  "private": true,
  "main": "./out/main/index.js",
  "dependencies": {
    "@centerpoint-gaming/steamworks.js": "file:../linux/shims/@centerpoint-gaming/steamworks.js",
    "@electron-toolkit/utils": "^4.0.0",
    "@sentry/electron": "7.13.0",
    "adm-zip": "^0.5.16",
    "archiver": "^7.0.1",
    "atomically": "^1.7.0",
    "axios": "^1.6.0",
    "base64url": "^3.0.1",
    "cpgwinrt": "file:../linux/shims/cpgwinrt",
    "discordjs": "file:../linux/shims/discordjs",
    "ds5js": "file:../linux/shims/ds5js",
    "electron-alert": "^0.1.20",
    "electron-store": "^8.0.1",
    "electron-window-state": "^5.0.3",
    "express": "^4.19.2",
    "express-interceptor": "^1.2.0",
    "image-size": "^1.0.2",
    "jimp": "^1.6.0",
    "koffi": "file:../linux/shims/koffi",
    "node-hid": "file:../linux/shims/node-hid",
    "node-ipc": "9.2.1",
    "os-name": "^4.0.0",
    "systeminformation": "^5.22.6",
    "temp": "^0.9.4",
    "uuid": "^8.3.2",
    "wineventjs": "file:../linux/shims/wineventjs",
    "wininputjs": "file:../linux/shims/wininputjs",
    "winreg": "file:../linux/shims/winreg",
    "ws": "^8.17.0",
    "xinputjs": "file:../linux/shims/xinputjs"
  },
  "devDependencies": {
    "electron": "^31.7.7"
  },
  "allowScripts": {
    "electron@31.7.7": true
  }
}
JSON

# 5. Dependencies
say "Installing dependencies (node and npm required)"
command -v npm >/dev/null || die "npm not found. Install Node.js 18+ and retry."
cd "$STAGE"
# Electron is large, so warn in advance rather than let it look like a hang.
npm install --no-audit --no-fund

# npm blocks postinstall scripts, and without it the Electron binary is not
# downloaded.
if [[ ! -x node_modules/electron/dist/electron ]]; then
  echo "  Electron binary was not downloaded, running its postinstall by hand"
  (cd node_modules/electron && node install.js)
fi

# 6. Tray icon (still in the staging tree)
say "Preparing the tray icon"
if [[ -f "$STAGE/resources/logo.ico" ]]; then
  python3 "$HERE/linux/tools/ico2png.py" "$STAGE/resources/logo.ico"
else
  echo "  logo.ico not found, skipping the icon patch"
fi

# Verify the staged build before touching app/. Anything missing here means the
# extraction or install failed, and the previous working app must be preserved.
for required in out/main/index.js config community-backup resources package.json node_modules; do
  [[ -e "$STAGE/$required" ]] || die "staged build is missing $required; previous app/ was left untouched"
done

# 7. Swap into place. app/ is moved aside as a rollback, never deleted up front.
cd "$HERE"
say "Swapping staged build into app/"
had_old=0
if [[ -e "$APP" ]]; then
  had_old=1
  mv -- "$APP" "$ROLLBACK" || die "could not move the old app/ aside; nothing was replaced"
fi
if ! mv -- "$STAGE" "$APP"; then
  if [[ -e "$ROLLBACK" ]]; then
    mv -- "$ROLLBACK" "$APP"
  fi
  die "could not swap the staged build in; previous app/ was restored"
fi

# 8. Bundle patches. patches/apply.py writes into the final app path, so it runs
# after the swap with an automatic rollback if it refuses the bundle. This keeps
# its state/backup files in the repository's patches/ directory as before.
say "Applying bundle patches"
if ! python3 patches/apply.py; then
  if [[ $had_old -eq 1 ]]; then
    rm -rf -- "$APP"
    mv -- "$ROLLBACK" "$APP"
    die "patch application failed; previous app/ restored from $ROLLBACK"
  fi
  rm -rf -- "$APP"
  die "patch application failed on a fresh build; remove $APP and retry"
fi

if [[ $had_old -eq 1 ]]; then
  # Keep the most recent rollback; older ones were created by earlier installs.
  for old in "$APP.old-"*; do
    if [[ -e "$old" && "$old" != "$ROLLBACK" ]]; then
      rm -rf -- "$old"
    fi
  done
  echo "  previous build kept as rollback: $ROLLBACK"
fi
trap - EXIT

# MangoWM + DMS keyboard-state symptom: appended runtime hook in steam-launch.sh
# emulates RMB on a tray icon after launch (`dms ipc call tray menu`). Detect now.
if command -v dms >/dev/null 2>&1 \
   && { pgrep -x mango >/dev/null 2>&1 || pgrep -x dms >/dev/null 2>&1 \
        || case "${XDG_CURRENT_DESKTOP:-}${XDG_SESSION_DESKTOP:-}" in *mango*|*Mango*) true;; *) false;; esac; }; then
  say "MangoWM + DMS detected"
  echo "  keyboard-state workaround enabled: steam-launch.sh calls linux/tools/dms_tray_recover.sh"
  echo "  (emulates RMB on a tray icon via 'dms ipc call tray menu'; no-op if DMS absent)"
fi

say "Done"
cat <<EOF

Launching:
  ./run.sh                            normal launch
  CROSSHAIR_X_DEBUG=9333 ./run.sh     with a DevTools debug port
  CROSSHAIR_X_NATIVE_WAYLAND=1 ./run.sh  without --ozone-platform=x11

The compositor puts the overlay above other windows. For Hyprland, paste the
contents of compositor/hyprland/crosshair-x-overlay.lua into
~/.config/hypr/custom/rules.lua and reload Hyprland.

Steam shortcut:
  python3 linux/tools/steam-shortcut.py --add     (Steam must be closed)

What works and what does not: see STATUS.md
EOF
