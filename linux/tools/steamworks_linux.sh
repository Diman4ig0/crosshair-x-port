#!/usr/bin/env bash
# Best-effort builder for a REAL Linux @centerpoint-gaming/steamworks.js binding.
#
# MIT source (not patching anything, not DRM/licensing bypass, not faking).
# Needs: git, node, npm, rust/cargo, @napi-rs/cli (fetched by npm ci), and a
# Steamworks SDK `libsteam_api.so` (redistributable; NOT shipped in Crosshair X;
# NOT steam_api64.dll; NOT patched). No network guarantees; review before running.
#
# Output target:
#   linux/shims/@centerpoint-gaming/steamworks.js/real/{index.js,package.json,LICENSE}
#   linux/shims/@centerpoint-gaming/steamworks.js/real/dist/linux64/steamworksjs.linux-x64-gnu.node
# Then provide libsteam_api.so and set LD_LIBRARY_PATH; run Steam; appid 1366800.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SHIM="$ROOT/linux/shims/@centerpoint-gaming/steamworks.js"
REAL="$SHIM/real"
SRC_REPO="${STEAMWORKS_JS_REPO:-https://github.com/Centerpoint-Gaming/steamworks.js.git}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "cloning MIT source: $SRC_REPO"
git clone --depth 1 "$SRC_REPO" "$TMP/src"
cd "$TMP/src"

echo "installing + building (napi-rs; needs Rust + Node + @napi-rs/cli via npm ci)"
npm ci --no-audit --no-fund
npm run build

mkdir -p "$REAL/dist/linux64"
cp -a index.js package.json LICENSE "$REAL/" 2>/dev/null || true
if [[ -d dist/linux64 ]]; then
  cp -a dist/linux64/. "$REAL/dist/linux64/"
else
  echo "WARNING: dist/linux64 not produced; check upstream build output name." >&2
fi

echo
echo "real package staged at $REAL"
echo "NEXT (not done by this script, nothing patched):"
echo "  - place libsteam_api.so (Steamworks SDK redistributable_bin/linux64) and set LD_LIBRARY_PATH"
echo "  - run logged-in Steam; appid 1366800; own Crosshair X; steam_appid.txt=1366800 next to app"
echo "  - verify: require shim -> init(1366800); NOT faking; NOT DRM/licensing bypass"
