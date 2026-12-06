STEAM INTEGRATION STATUS (current machine snapshot)
===================================================

Port version: **Stable alpha v0.5** (see `VERSION`; port-authored code
GPL-3.0-or-later). Source app: **Crosshair X 15.5.6**, Steam **appid 1366800**.
This document records what is **actually verified on this machine right now**,
not what is hoped for. No faking, no DRM/licensing bypass, no `steam_api64.dll`
patch, no injected game code, no anti-cheat bypass.

Short version
-------------
- `@centerpoint-gaming/steamworks.js` in this port is a **transparent
  passthrough "cable" shim**, NOT a stub, NOT a fake, NOT a DRM bypass
  (`linux/shims/@centerpoint-gaming/steamworks.js`).
- The **real Linux Steamworks binding is bundled in this repo** at
  `linux/shims/@centerpoint-gaming/steamworks.js/real/` and is installed by
  default into GAME_DIR by install.sh (`--no-dest`/`--repo-only` opt out).
- With real binding + `SteamAppId=1366800` + `SteamGameId=1366800` + running,
  logged-in Steam + ownership + `steam-launch.sh`, **read-only** Steamworks is
  **verified** and **Steam Workshop items are working** (user-confirmed +
  measured). 
- **app-level `setAchievement`+`store` -> real Steam achievement: WORKS
  (user-confirmed achievements work; read-only independently verified; no
  faking).** Writing still needs explicit consent; cannot be undone; we did
  not write-test ourselves. Workshop-write/stats-write app-level still NOT
  independently verified; nothing is faked.

Current machine state (measured read-only)
-------------------------------------------
- Steam root: `/home/f0z/.local/share/Steam`; libraries:
  `/home/f0z/.local/share/Steam`, `/mnt/TOM/Steam`, `/mnt/data/SteamLibrary`
  (`linux/tools/steam_path.py`, `steamapps/libraryfolders.vdf`). Steam running +
  logged in.
- Original app: `/mnt/data/SteamLibrary/steamapps/common/CrosshairX`
  (appid 1366800, `appmanifest_1366800.acf`, `CrosshairX.exe` + `resources/
  app.asar`); `appInstallDir` reported exactly this. Ownership confirmed.
- `apps.isSubscribedApp(1366800) = true`; `apps.isAppInstalled(1366800) =
  true`; `utils.getAppId() = 1366800`; `SteamAPI_Init(): Loaded
  '.../linux64/steamclient.so' OK`.
- Steam Workshop content for appid 1366800 present and loaded
  (`steamapps/workshop/content/1366800`, `steam:<id>`, UGC images;
  `source.type = steam-workshop`, `UGCProvider.SteamWorkshop`, `steamWorkshopId`).
- Steam achievements: `achievement.names()` -> **17** (`ACH_FIRST_CROSSHAIR`,
  `ACH_APPLY_*`, `ACH_DOWNLOADS_*`, ...); `achievement.activate/isActivated/
  clear/names` exposed. **Not tested writing** (no faking; would need explicit
  user consent; cannot be undone).
- `stats.getInt/setInt/store/resetAll` exposed; observed app calls
  `steamworks.stats.setInt("NUM_CROSSHAIRS_APPLIED", N) -> true` and
  `steamworks.stats.store -> true` forwarded. **app-level effect in Steam not
  independently re-verified.**
- `workshop.*` exposed: `getSubscribedItems`, `getUserItems`, `getAllItems`,
  `getItems`, `getItem`, `state`, `download`, `downloadInfo`, `installInfo`,
  `subscribe`, `unsubscribe`, `createItem`, `updateItem`, `updateItemWithCallback`,
  `deleteItem`, `UGCType`, `UGCQueryType`, `UserListType`, `UserListOrder`,
  `UgcItemVisibility`, `UpdateStatus`. `overlay.activateToWebPage`. `apps.*`
  (`isSubscribedApp`,`isAppInstalled`,`appInstallDir`,`appOwner`,`isSubscribed`,
  `appBuildId`,`isDlcInstalled`,...). `callback.SteamCallback`,
  `internalInit/runCallbacks@30Hz/restartAppIfNecessary`. friends/cloud/input/
  matchmaking/auth/networking present. **Only read-only verified.**
- shim logs `[steamworks-passthrough] <key> called/result/threw`; on missing
  real binding / failed init it returns **inert** + logs, **not** success.

Where the real Linux binding is (bundled in repo, installed by default)
------------------------------------------------------------------------
- `linux/shims/@centerpoint-gaming/steamworks.js/real/` ->
  `dist/linux64/steamworksjs.linux-x64-gnu.node` + `dist/linux64/
  libsteam_api.so` + `index.js` + `package.json` + `LICENSE`.
- `/tmp/opencode/steamworks-js-src/dist/linux64/...` (+ `target/.../libsteam_api.so`,
  `sdk/redistributable_bin/linux64/libsteam_api.so`, source tree; **not created
  by this port; not removed**).
- `/home/f0z/.cargo/git/checkouts/steamworks-rs-.../steamworks-sys/lib/steam/
  redistributable_bin/linux64/libsteam_api.so`.
- Original shipped Crosshair X ships ONLY win64 `steamworksjs.win32-x64-msvc.node`
  + `steam_api64.dll`; **no Linux binding in the app**.
- Real package: MIT-licensed napi-rs `@centerpoint-gaming/steamworks.js`
  (shipped app references **v0.5.0**; this machine's real base build is
  **ceifa 0.4.0**-style; **equality NOT verified**); source
  `github.com/Centerpoint-Gaming/steamworks.js` (also `github.com/ceifa/
  steamworks.js`); `x86_64-unknown-linux-gnu`. Steamworks SDK `libsteam_api.so`
  redistributable.

Licensing honesty:
  - `real/index.js` + `real/package.json` (the JS package) are MIT-licensed
    (see `real/LICENSE`, copyright Gabriel Francisco Dos Santos).
  - `real/dist/linux64/libsteam_api.so` is the Steamworks SDK redistributable
    binary and is NOT relicensed MIT here. It carries separate Steamworks SDK
    redistribution terms; this port makes no claim that libsteam_api.so is GPL,
    MIT, or otherwise relicensed, and claims no legal clearance for it beyond
    what the upstream provider states. If no separate Steamworks SDK license is
    available, no redistribution clearance is claimed for libsteam_api.so.

How to enable (this port; no faking; no DRM bypass)
---------------------------------------------------
- Launch via **`steam-launch.sh`** or Steam `steam_redirect.sh`
  (`SteamAppId=1366800`, `SteamGameId=1366800`); **`run.sh` alone is NOT
  enough** (no appid, no real-Steamworks wiring -> honest inert; earlier cause
  of disappeared Workshop). Proton may stay; `%command%` ignored; original exe
  not started. 
- Provide real binding **without changing repo policy**:
  - `CROSSHAIR_X_STEAMWORKS_JS=/abs/path/to/real`, or
  - put real package at `linux/shims/@centerpoint-gaming/steamworks.js/real/`
    (`real/dist/linux64/steamworksjs.linux-x64-gnu.node` + `libsteam_api.so`),
    or `npm install`, or build `linux/tools/steamworks_linux.sh`.
  - `LD_LIBRARY_PATH` to `libsteam_api.so` (`steam-launch.sh` auto-adds
    `real/dist/linux64` / `real`); shim clears Steam overlay `LD_PRELOAD`.
- Verify read-only: `node linux/tools/steamworks_introspect.js <target>`;
  `linux/tools/steamworks_linux.sh`; `python3 -m pytest tests/test_steamworks_*`;
  opt-in `tests/test_steamworks_real.py`. No writes.
- Real Steamworks STILL requires: running logged-in Steam, appid 1366800,
  **ownership**, app-level wiring, achievement definitions in Steamworks,
  `restartAppIfNecessary`, `runCallbacks@30Hz`. 

What is NOT claimed (honest limits)
-----------------------------------
- `setAchievement` + `store` end-to-end -> real Steam achievement: **WORKS
  (user-confirmed; not re-tested writing by us; no faking);** writing needs
  explicit consent + cannot be undone.
- Workshop **write** (`subscribe/unsubscribe/download/createItem/updateItem/
  deleteItem`...) **not verified**; Workshop **listing/read** works for this
  user. `stats.setInt→true` observed but Steam-side effect not re-verified.
- shipped v0.5.0 scoped package == this ceifa 0.4.0 base **not verified**.
- `@centerpoint-gaming/steamworks.js` shim version in repo is `0.0.0`
  (passthrough); real binding version is whatever you provide.
- No DRM/licensing bypass; no `steam_api64.dll` patch; no faking
  achievements/stats/Workshop; no injected game code; no anti-cheat bypass.
- Repo `STATUS.md` intentionally keeps **NOT IMPLEMENTED / NOT VERIFIED**
  conservative labels; this snapshot records **current machine truth**, not a
  guarantee for other machines/Steam states.

See also `STATUS.md` (Steamworks sections), `NOTICE.md`, `README.md`,
`PLAN.md` (пункт 2 first), `linux/shims/@centerpoint-gaming/steamworks.js/`.
