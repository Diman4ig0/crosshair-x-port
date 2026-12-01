MangoWM
=======

MangoWM (Wayland tiling compositor, dwl/mango lineage; verified on
mango 0.18.6). Append `crosshair-x-overlay.conf` to your mango config
(commonly ~/.config/mango/config.conf), then reload MangoWM.

    window_rule=is_overlay:1,is_floating:1,title:^__CROSSHAIR_OVERLAY$
    window_rule=is_overlay:1,is_floating:1,is_open_silent:1,title:^__CROSSHAIR_OVERLAY$

Validate without applying: `mango -p -c your-config.conf` (returns 0 when no
rule errors; unrelated missing includes in your own config may print ERROR).

VERIFIED
--------

MangoWM is a verified compositor for this port: on the author's MangoWM
machine the port's basic functionality fully works. The crosshair overlay
(window title __CROSSHAIR_OVERLAY, XWayland `--ozone-platform=x11`, the port's
default) is floating + overlay + open-silent; clicks pass through; basic
Crosshair X features work. Overlay-on-every-workspace / above-fullscreen
behaviour depends on your MangoWM build's `is_overlay` semantics; check
`mango -p` + your session.

This repo marks MangoWM "tested, basic functionality fully works", distinct
from Hyprland (deeply measured) and from untested Sway/KDE/niri/GNOME.

NOTES
-----

- is_overlay draws above normal windows (and fullscreen where MangoWM allows);
  pure-Wayland click-through details are app/compositor dependent, hence XWayland.
- The app itself can't guarantee "above everything on every workspace"; that
  is compositor state. If your MangoWM version lacks `is_overlay`, `is_floating`
  + restart-on-workspace is the honest fallback (see port STATUS.md).
- No dragging lockout in the port for MangoWM; configure keybinds in mango if needed.
