WHAT THIS ARCHIVE CONTAINS
===========================

Crosshair X is the property of CenterPoint Gaming. This archive contains no
Crosshair X code. It holds only:

  - the changes the port makes to the application, expressed as exact string
    replacements (patches/patches.json)
  - stubs for the Windows modules, written from scratch for this port
  - tools: a standalone Electron asar reader, icon extraction, shortcuts.vdf
    editing
  - compositor configurations
  - documentation

None of the above contains excerpts from the bundle, decompiled application
code, or Crosshair X binary files.


WHY IT IS SHAPED THIS WAY
-------------------------

install.sh unpacks app.asar from the copy of the application already installed
in the user's Steam library. The archive therefore stays useful without
redistributing anyone's code: the recipient runs one command and gets a working
port built from their own copy.

This is convenient for developers too. There is no question of where a binary
came from, and no need to run one, just read the diff.


STEAMWORKS ON LINUX

The real Linux Steamworks binding is bundled in this repo at
`linux/shims/@centerpoint-gaming/steamworks.js/real/` (MIT-licensed JS package,
ceifa/steamworks.js v0.4.0-style) and ships with install.sh by default, so no
separate local copy is required.

Licensing honesty:
  - `real/index.js` + `real/package.json` (the JS package) are MIT-licensed
    (see `real/LICENSE`, copyright Gabriel Francisco Dos Santos).
  - `real/dist/linux64/libsteam_api.so` is the Steamworks SDK redistributable
    binary and is NOT relicensed MIT here. It carries separate Steamworks SDK
    redistribution terms; this port makes no claim that libsteam_api.so is GPL,
    MIT, or otherwise relicensed, and claims no legal clearance for it beyond
    what the upstream provider states. If no separate Steamworks SDK license is
    available, no redistribution clearance is claimed for libsteam_api.so.

With real binding + `SteamAppId=1366800` + running logged-in Steam + appid
1366800 + ownership + `steam-launch.sh`, read-only Steamworks is verified on
this machine and Steam Workshop items are working (user-confirmed).

This port does NOT bypass Steam DRM/licensing, does NOT patch steam_api64.dll,
does NOT fake Steam achievements/stats/Workshop, does NOT inject game code, and
does NOT bypass anti-cheat. Workshop is read-only verified; no Workshop writes
are performed by default.

No original Crosshair X code is bundled; no app.asar is patched by this repo
(except the targeted, reverting patches/patches.json applied to the user's own
unpacked build).


PORT LICENSING
--------------

The port code (patches, stubs, tools, documentation) in this repository is
licensed under the GNU General Public License v3.0 or later
(GPL-3.0-or-later); see LICENSE. The license covers only the port-authored
code. Before publishing, check that the Crosshair X licence permits
derivative works; that licence, not LICENSE, governs Crosshair X itself,
which is the property of CenterPoint Gaming and is not redistributed here.
The author offers CenterPoint Gaming separate permission to incorporate
these contributions into the official Crosshair X; see LICENSE. A separate
grant to CenterPoint Gaming is recorded in CENTERPOINT-GAMING-LICENSE.md:
in case CenterPoint Gaming decides to take this port as a basis for an
official Crosshair X release for Linux on Steam, the port-authored
contributions are provided to it WITHOUT OBLIGATIONS (no GPL/source-sharing
requirement, no notices, no reciprocity, no royalty); Crosshair X itself is
not covered and its own license terms are unaffected.


PORT VERSION
------------
**Stable alpha v0.5** (VERSION). Port-authored code GPL-3.0-or-later.
Steam integration current-machine status: docs/STEAM_INTEGRATION.md.
No DRM/licensing bypass; no faking; real Linux Steamworks binding bundled at
`linux/shims/@centerpoint-gaming/steamworks.js/real/` (MIT JS package;
`libsteam_api.so` carries separate Steamworks SDK redistribution terms, not
relicensed here). app-level `setAchievement`+`store`->real achievement WORKS
(user-confirmed); no faking; not re-tested writing by us. Workshop = read-only
verified only; no Workshop writes by default.
Discord Rich Presence PARTIALLY WORKS (Linux Discord IPC; not full Game SDK; no faking).
