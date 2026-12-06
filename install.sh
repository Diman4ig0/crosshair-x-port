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
#   ./install.sh                      search app.asar in the Steam libraries,
#                                       then install a self-contained port into
#                                       the same CrosshairX folder (GAME_DIR) by
#                                       default
#   ./install.sh /path/to/app.asar    explicit path to app.asar
#   ./install.sh --dest DIR           install the self-contained port into DIR
#                                       instead of the default GAME_DIR
#
# Default: after finding app.asar, the port is installed as a self-contained
# copy into GAME_DIR (the original CrosshairX folder, e.g.
# /mnt/data/SteamLibrary/steamapps/common/CrosshairX). Nothing in GAME_DIR
# references the repo afterwards, so the repo can be deleted. Original game
# files are never touched; only new port files (app/, steam-launch.sh, run.sh,
# linux/tools/steam_redirect.sh, linux/shims/.../real/) are added. Existing
# generated port files are backed up with a timestamp before being replaced; a
# conflict with an original/unknown file we cannot identify aborts honestly.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HERE/app"
ASAR_LS="$HERE/docs/tools/asar_ls.py"

say() { printf '\n== %s\n' "$*"; }
die() { printf '\nError: %s\n' "$*" >&2; exit 1; }

# 1. Find app.asar
say "Looking for app.asar"

DEST=""
ASAR=""
REPO_ONLY=0
while [[ $# -ge 1 ]]; do
  case "$1" in
    --dest)
      shift
      [[ $# -ge 1 ]] || die "--dest requires a directory argument"
      DEST="$1"
      shift
      ;;
    --dest=*)
      DEST="${1#--dest=}"
      shift
      ;;
    --no-dest|--repo-only)
      REPO_ONLY=1
      shift
      ;;
    *)
      ASAR="$1"
      shift
      ;;
  esac
done

if [[ -n "$ASAR" ]]; then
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

# Default persistent self-contained install: unless the user asked for repo-only
# (--no-dest/--repo-only) or an explicit --dest DIR, install the self-contained
# port into GAME_DIR (the original CrosshairX folder). Nothing in GAME_DIR
# references the repo afterwards, so the repo can be deleted. Original game
# files are never touched; only new port files are added.
if [[ -z "$DEST" && $REPO_ONLY -eq 0 ]]; then
  DEST="$GAME_DIR"
fi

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

# 9. Persistent self-contained install into GAME_DIR by default (unless
# --no-dest/--repo-only was given, or --dest DIR overrides). Copies the built
# app + launchers + vendored shims into DEST so the installed port has no
# repo-relative references and survives repo deletion. Original game files in
# GAME_DIR are never touched; only new port files are added.
#
# Re-run safety: previously generated port files are backed up with a timestamp
# before being replaced. A conflict with an original/unknown file we cannot
# identify as our own previous install aborts honestly. No Steam/global/user
# config is touched; no original app files are modified; no steam_api64.dll,
# no app.asar patch, no localconfig, no shortcuts, no /usr, no global env.
if [[ $REPO_ONLY -eq 0 ]]; then
  # A self-contained install needs these sources present in this repository
  # copy. If they are absent (e.g. a test/minimal repo with only install.sh +
  # app.asar), skip the persistent install with an honest message rather than
  # failing the app staging/rollback that already succeeded. The full repo has
  # all of these, so the default persistent install still applies there.
  PERSIST_SOURCES="steam-launch.sh run.sh linux/tools/steam_redirect.sh \
                   linux/shims/@centerpoint-gaming/steamworks.js/real"
  MISSING=""
  for s in $PERSIST_SOURCES; do
    [[ -e "$HERE/$s" ]] || MISSING="$MISSING $s"
  done
  if [[ -n "$MISSING" ]]; then
    say "Persistent self-contained install skipped"
    echo "  Missing sources in this repository copy:$MISSING"
    echo "  Run install.sh from the full repo for a self-contained install into GAME_DIR."
    echo "  Use --no-dest/--repo-only for a repo-only build."
  else
    say "Installing self-contained port into $DEST"
    DEST="$(cd "$DEST" 2>/dev/null && pwd || (mkdir -p "$DEST" && cd "$DEST" && pwd))"
    [[ -d "$DEST" ]] || die "destination is not a directory: $DEST"

    PORT_FILES="app steam-launch.sh run.sh linux/tools/steam_redirect.sh \
                linux/shims/@centerpoint-gaming/steamworks.js/real"
  MANIFEST="$DEST/.install-port-manifest"
  STAMP="$(date -u +%Y%m%dT%H%M%SZ)-$$"

  # Load the manifest of files we installed before, if any. A target that
  # exists and is listed in the manifest is our own previous install:
  # back it up and replace. A target that exists but is NOT in the manifest
  # is an original/unknown file: abort honestly rather than clobber it.
  declare -A OWNED=()
  if [[ -f "$MANIFEST" ]]; then
    while IFS= read -r f; do
      [[ -n "$f" ]] && OWNED["$f"]=1
    done < "$MANIFEST"
  fi

  CONFLICT=""
  for f in $PORT_FILES; do
    if [[ -e "$DEST/$f" && -z "${OWNED[$f]:-}" ]]; then
      CONFLICT="$f"; break
    fi
  done
  [[ -z "$CONFLICT" ]] || die "destination already contains $CONFLICT which is not a file this installer created; refusing to overwrite. Remove it or choose another --dest"

  # Back up our own previously generated files before replacing them.
  for f in $PORT_FILES; do
    if [[ -e "$DEST/$f" ]]; then
      mv -- "$DEST/$f" "$DEST/$f.old-$STAMP" \
        || die "could not back up existing $DEST/$f; nothing was replaced"
      echo "  backed up previous $f -> $f.old-$STAMP"
    fi
  done

  # Copy app/ fully, then replace repo-relative symlinks in app/node_modules with
  # real copies of the shim sources so nothing in DEST points back into the repo.
  cp -a -- "$APP" "$DEST/app"
  for shim in cpgwinrt discordjs ds5js koffi node-hid wineventjs wininputjs \
              winreg xinputjs "@centerpoint-gaming/steamworks.js"; do
    link="$DEST/app/node_modules/$shim"
    if [[ -L "$link" ]]; then
      rm -- "$link"
      src="$HERE/linux/shims/$shim"
      [[ -d "$src" ]] || die "shim source missing: $src"
      cp -a -- "$src" "$link"
    fi
  done

  # Copy launchers + redirector (each resolves paths relative to itself, so the
  # copy is self-contained and references nothing in this repository).
  cp -a -- "$HERE/steam-launch.sh" "$HERE/run.sh" "$DEST/"
  mkdir -p -- "$DEST/linux/tools"
  cp -a -- "$HERE/linux/tools/steam_redirect.sh" "$DEST/linux/tools/steam_redirect.sh"

  # Vendored real Steamworks binding (MIT JS + Steamworks SDK redistributable
  # libsteam_api.so, documented separately; NOT silently added).
  mkdir -p -- "$DEST/linux/shims/@centerpoint-gaming/steamworks.js"
  cp -a -- "$HERE/linux/shims/@centerpoint-gaming/steamworks.js/real" \
           "$DEST/linux/shims/@centerpoint-gaming/steamworks.js/real"

  # Record what we installed so re-runs can distinguish our files from the
  # user's original game files.
  : > "$MANIFEST"
  for f in $PORT_FILES; do
    printf '%s\n' "$f" >> "$MANIFEST"
  done

  say "Self-contained install complete at $DEST"
  cat <<EOF

  The installed port at $DEST references nothing in this repository. It can be
  used after this repository is deleted.

  Launch the Steam-integrated copy:
    $DEST/steam-launch.sh

  To register with Steam, add $DEST/linux/tools/steam_redirect.sh as a
  non-Steam game (Steam must be closed while editing the shortcut).

EOF
fi   # close else (persistent sources present)
fi   # REPO_ONLY -eq 0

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
