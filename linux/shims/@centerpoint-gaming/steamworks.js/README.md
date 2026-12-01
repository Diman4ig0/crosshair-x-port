@centerpoint-gaming/steamworks.js — Linux passthrough shim
==========================================================

This directory normally contains only `index.js`, which replaces the original
Windows-only `@centerpoint-gaming/steamworks.js`. **This shim is not a fake.**

The original package is MIT-licensed, built with napi-rs, and declares
`x86_64-unknown-linux-gnu`. Source: https://github.com/Centerpoint-Gaming/steamworks.js
The shipped Crosshair X contains only `dist/win64/steamworksjs.win32-x64-msvc.node`
+ `steam_api64.dll`. To make real Steamworks work on Linux you provide a real
Linux binding here or via env; this shim then acts as a transparent CABLE,
forwarding every call unchanged to real Steamworks (`steam_api`) on your own
Steam. It does NOT fake achievements/stats/Workshop, does NOT bypass Steam
DRM/licensing/Steamworks, and does NOT patch `steam_api64.dll`.

How to enable real Steamworks on Linux (honest; needs verification)
-------------------------------------------------------------------
1. Build the Linux native binding from MIT source:
     git clone https://github.com/Centerpoint-Gaming/steamworks.js.git
     cd steamworks.js && npm ci && npm run build        # @napi-rs/cli; needs Rust + Node
   produces `dist/linux64/steamworksjs.linux-x64-gnu.node`.
   (npm registry `npm.pkg.github.com` may need a GitHub token for the scoped
   package; building from git avoids that. Original repo is MIT.)
2. Provide `libsteam_api.so` (Steamworks SDK redistributable_bin/linux64;
   NOT the shipped `steam_api64.dll`; NOT patched; NOT a DRM workaround).
3. Place real package here as `./real/` (real/index.js + real/package.json +
   real/dist/linux64/steamworksjs.linux-x64-gnu.node + libsteam_api.so), OR
   set `CROSSHAIR_X_STEAMWORKS_JS=/abs/path/to/@centerpoint-gaming/steamworks.js`.
   Helper: `linux/tools/steamworks_linux.sh`.
4. Run a logged-in Steam; appid 1366800; own Crosshair X; `steam_appid.txt`
   containing `1366800` next to the app (NOT patching anything); `SteamAppId=
   1366800`. Keep `LD_LIBRARY_PATH` pointing at libsteam_api.so.
5. The app calls `init(1366800)`. Real `init` THROWS if it cannot init Steam;
   on failure this shim returns an inert object, NOT success.

What is forwarded (not faked)
-----------------------------
Everything the real package exposes after `init`: apps, userStats
(setAchievement/storeStats/clearAchievement/stats...), workshop/UGC, friends,
overlay, input, store, utils, runCallbacks (scheduled by real init at 30Hz),
restartAppIfNecessary, electronEnableSteamOverlay. We forward args verbatim,
re-throw errors, don't invent methods, don't report capability we don't have.

Honest limits
-------------
Can't guarantee Crosshair X's `unlocker`/`incrementer` are wired to real
userStats on this port (app-level still needs verification; `wineventjs`/
`winreg` stubs are separate), can't verify your Steamworks appid achievement
definitions, can't test against your Steam here. No DRM/licensing bypass; no
faking. NOT implemented/tested in this repo build by default; needs the Linux
binding above.
