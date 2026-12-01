#!/usr/bin/env bash
# Steam Launch Options redirector (works WITH Proton, no need to disable it).
# Steam calls this with %command% appended (proton waitforexitandrun <exe>).
# We deliberately IGNORE those args and exec the Linux port launcher. The real
# CrosshairX.exe is never started; no game/Steam file is patched; no DRM bypass.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
exec "$ROOT/steam-launch.sh"
