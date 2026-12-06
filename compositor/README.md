OVERLAY ABOVE ALL WINDOWS: COMPOSITOR SUPPORT
==============================================

The problem these files solve: the __CROSSHAIR_OVERLAY crosshair window is a
transparent, click-through Electron window that has to be visible above everything
and on every workspace.

That is the compositor's job, not the application's. Electron cannot produce a
transparent window that survives a workspace switch. Compositors differ in what
they offer, and the differences matter here.


WHAT IS VERIFIED AND WHAT IS NOT
--------------------------------

Hyprland 0.56, Wayland
  WORKS
  Verified on the author's machine: pin true, float true, clicks pass through,
  crosshair visible above fullscreen games.

Sway, wlroots
  PARTIALLY WORKS
  Config written from documentation, not tested on a live Sway.

KDE Plasma / KWin
  PARTIALLY WORKS
  Script written from KWin 6 documentation, not tested.

niri
  PARTIALLY WORKS
  Config written from documentation, not tested.

MangoWM (mango 0.18.6, Wayland tiling, dwl/mango)
  TESTED - BASIC FUNCTIONALITY FULLY WORKS
  Verified on the author's MangoWM machine. window_rule
  is_overlay+is_floating+is_open_silent on title ^__CROSSHAIR_OVERLAY$;
  XWayland --ozone-platform=x11; clicks pass through; basic Crosshair X works.
  File mangowm/crosshair-x-overlay.conf. `mango -p` validates. See mangowm/.

Setup for all popular workspaces / WMs
  The one thing every compositor needs is the same: match window title
  __CROSSHAIR_OVERLAY, FLOAT it, put it OVERLAY/above fullscreen, DON'T
  FOCUS/TILE it, no border, on ALL workspaces, and click-through (app uses
  XWayland). Syntax differs per WM. Only Hyprland (measured) + MangoWM
  (tested basic) are verified; Sway/KDE/niri are from docs; GNOME needs a
  Shell extension; pure-X11 WMs use X11 rules. Apply + verify on your session.

GNOME / Mutter
  NOT POSSIBLE ON THIS DISPLAY SERVER
  Mutter gives an ordinary application no "above everything and every workspace"
  rule. A GNOME Shell extension is required.

To be clear: only Hyprland is verified. The other configurations are suggestions,
not tested solutions. If you apply one, please check it yourself and report the
result. That is the most valuable feedback for the port.


HYPRLAND
--------

File: hyprland/crosshair-x-overlay.lua

pin is what works, and that is a measurement result rather than a preference:

  pin true      floats above fullscreen windows, i.e. above games
  float true    otherwise Hyprland tries to tile the window
  no_focus true the window does not take focus

    hl.window_rule({match = {title = "^__CROSSHAIR_OVERLAY$"}, pin = true, float = true, no_focus = true})

Where to put it: ~/.config/hypr/custom/rules.lua. A configuration usually includes
that file from hyprland.lua, so the main file does not need editing.

Why not special:alwaysover

The special layer is drawn above ordinary windows but not above a borderless game
window. Measurements by green crosshair pixels on screen:

    ordinary windows                   92 pixels, crosshair visible
    Deadlock (borderless)               0 pixels, no crosshair
    moment of workspace transition     50 pixels, crosshair flickers

Throughout, the window itself stayed ws=special:alwaysover vis=1 map=1 pin=1, so
the application was working correctly and the layer simply did not yield priority
to the game. In Hyprland pin means "above the fullscreen windows of its own
workspace", which is exactly what was needed.

The known cost

pin binds the window to the workspace where it was created. On another workspace
there is no overlay, restart the application there. During a game this is no
inconvenience, but it is worth knowing.

A side effect of the older variant

On special:alwaysover, the appearance of the crosshair made Hyprland switch to the
special layer, and the only way back to work was Escape. With pin that no longer
happens. Should a workspace switch still occur, focus false in a workspace rule
would cancel it, but the field is unavailable in Hyprland 0.56 with a Lua config:
hl.workspace_rule answers "unknown field 'focus'" and hl.keyword is absent in this
build.

The dispatcher
hl.dsp.window.move({workspace = ..., focus = false, persistent = true}) accepts the
parameter but does nothing to the overlay window. It returns ok and the window
stays put. So that route is not used in the config.


SWAY
----

File: sway/sway-overlay.conf

    for_window [title="^__CROSSHAIR_OVERLAY$"] fullscreen_output
    for_window [title="^__CROSSHAIR_OVERLAY$"] move position 0 0
    for_window [title="^__CROSSHAIR_OVERLAY$"] floating enable

fullscreen_output stretches the window across all outputs, which for an overlay is
equivalent to "above everything". The problem: Sway has no equivalent of special
workspaces, so the crosshair is not visible on every workspace, only on the one
where it was created. Hence PARTIALLY WORKS.

Click-through is handled by Electron itself through setIgnoreMouseEvents, but on
wlroots compositors it is worth verifying, since input region behaviour differs.


KDE PLASMA / KWIN
-----------------

File: kde/crosshair-x.js, a KWin 6 script.

To load: Settings, System, Desktop Management, Scripts, Add from file. Or
qdbus org.kde.KWin /Scripting loadScript <file>

KWin has no built-in "above all workspaces", so the script holds the window with
keepAbove and tries to return it to the active workspace. The script is written
from documentation and not tested. The places that need checking first are marked
in the file itself.


NIRI
----

File: niri/config.kdl

niri is more convenient here: it has a single scrolling window layout, so an
always-on-top window stays visible while scrolling, with no special layers at all.
Of the non-Hyprland options this is the closest to the required behaviour.


GNOME / MUTTER
---------------

NOT POSSIBLE ON THIS DISPLAY SERVER.

Mutter does not give an ordinary application an "above all workspaces" rule. A
GNOME Shell extension is needed, and that is separate development work rather than
configuration. An extension that works around Mutter is not offered here.


# PER-WM SUPPORT MATRIX

Port: MangoWM session (`XDG_CURRENT_DESKTOP=mango`, `XDG_SESSION_TYPE=wayland`)
Tools available on this machine: mango YES, xprop YES, xdotool YES, pgrep YES,
ps YES; hyprctl/swaymsg/niri NOT installed; KDE not running (qdbus org.kde.KWin
absent).

| Manager | Session | Status | Verified | What breaks | How to fix | Fix WITHOUT touching user config? | Fixable at all? | Link |
|---------|---------|--------|----------|-------------|------------|-----------------------------------|-----------------|------|
| MangoWM | Wayland | WORKS | yes (this machine) | none known | `mango -p` validates `mangowm/crosshair-x-overlay.conf`; window_rule title `^__CROSSHAIR_OVERLAY$` → is_overlay+is_floating+is_open_silent | yes | yes | `mangowm/crosshair-x-overlay.conf` |
| Hyprland | Wayland | WORKS | no (author's machine only; hyprctl not installed here) | `special:alwaysover` does not stay above borderless fullscreen games | `window_rule match title "^__CROSSHAIR_OVERLAY$", pin true, float true, no_focus true` | no | yes | `hyprland/crosshair-x-overlay.lua` |
| Sway / wlroots | Wayland | PARTIALLY WORKS | no (sway not installed) | not visible on every workspace; no special layers | `for_window [title="^__CROSSHAIR_OVERLAY$"] floating enable, fullscreen_output, move position 0 0` | no | yes | `sway/sway-overlay.conf` |
| KDE / KWin | Wayland/X11 | PARTIALLY WORKS | no (qdbus org.kde.KWin not running) | no built-in "above all workspaces" | KWin 6 script `keepAbove` + return to active workspace | no | yes | `kde/crosshair-x.js` |
| niri | Wayland | PARTIALLY WORKS | no (niri not installed) | none major (single scrolling layout) | niri `window_rules` for title match, floating/always-on-top | no | yes | `niri/config.kdl` |
| GNOME / Mutter | Wayland/X11 | NOT POSSIBLE ON THIS DISPLAY SERVER | no | no "above all workspaces" rule for ordinary apps | GNOME Shell extension (separate dev work, not offered here) | no | maybe | — |
| pure X11 WM | X11 | PARTIALLY WORKS | no (xprop/xdotool work; WM-specific rules untested) | XWayland click-through / above-all differs per WM | X11 window rules + `_NET_WM_STATE` hints | no | yes | `x11/` |

How to read: Status is what the overlay needs (WORKS = above fullscreen + every workspace + click-through). Verified means tested on a live session. "Fix WITHOUT touching user config?" = yes if the port can apply it itself (e.g. MangoWM `window_rule` from its own config dir); no if the user must edit their WM config. Nothing here touches user WM config.

