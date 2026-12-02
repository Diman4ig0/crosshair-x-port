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


LIMITS THIS ARCHIVE DOES NOT LIFT
---------------------------------

Steam DRM and licensing are neither bypassed nor touched.

Steamworks is NOT a pure stub on Linux (transparent passthrough cable; honest inert when no real binding). Corrected: @centerpoint-gaming/steamworks.js
v0.5.0 is MIT-licensed, napi-rs, Linux-capable (x86_64-unknown-linux-gnu) with
source upstream github.com/ceifa/steamworks.js (github.com/Centerpoint-Gaming/steamworks.js referenced in shipped package.json is not accessible); it is not sourceless.
But the shipped app has only a win64 build + steam_api64.dll, and real
Steamworks would need a Linux binding + libsteam_api.so + appid + Steam +
ownership + real calls. This port will NOT replace it by bypassing DRM, by
patching steam_api64.dll, or by faking stats/achievements/workshop.

Game files are not modified, no code is injected into game processes, and
anti-cheat is not bypassed.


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
No DRM/licensing bypass; no faking; real Steamworks NOT bundled; app-level `setAchievement`+`store`->real achievement WORKS (user-confirmed); no faking; not re-tested writing by us.
Discord Rich Presence PARTIALLY WORKS (Linux Discord IPC; not full Game SDK; no faking).
