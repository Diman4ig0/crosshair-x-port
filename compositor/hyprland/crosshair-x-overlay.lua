-- Hyprland rules for the Crosshair X crosshair overlay.
--
-- IMPORTANT: this is a template for your configuration, not a file to drop
-- silently into ~/.config/hypr. Rules applied via `hyprctl eval` only last until
-- Hyprland reloads, so for a permanent effect they have to live in the config.
--
-- Where to put them:
--   1) window rules   -> ~/.config/hypr/custom/rules.lua
--   2) drag lockout   -> ~/.config/hypr/custom/keybinds.lua
-- Both files are normally included from hyprland.lua (require("custom.rules") and
-- require("custom.keybinds")), so the main config does not need changing.
--
-- Revert: delete the added block, then `hyprctl reload`.
--
-- ---------------------------------------------------------------------------
-- What and why
--
-- 1) The overlay must stay above everything.
--    Electron cannot do this itself: on Linux a transparent window stays
--    _NET_WM_WINDOW_TYPE_NORMAL and lives on the workspace where it was created.
--    So the compositor does it, hence the rule here.
--      - pin — floats above fullscreen windows, i.e. above games;
--      - float — otherwise Hyprland tries to tile it;
--      - no_focus — the window does not take focus.
--
--    Why pin and not workspace "special:alwaysover": the special layer is drawn
--    above ordinary windows but NOT above a borderless game window. Measured by
--    green crosshair pixels on screen:
--      ordinary windows                  92 pixels — crosshair visible
--      Deadlock (borderless)              0 pixels — no crosshair
--      moment of workspace transition    50 pixels — crosshair flickers
--    Throughout, the window stayed ws=special:alwaysover vis=1 map=1 pin=1, so
--    the application was working correctly and the layer simply did not yield
--    priority to the game.
--
--    Cost: pin binds the window to the workspace where it was created. On another
--    workspace there is no overlay — restart the application there.
--
-- 2) Dragging is forbidden with a window-filtered binding.
--    This Hyprland (0.56) has no no_drag field in window_rule — verified by
--    trying field names, hl.window_rule answers "unknown field". So the only
--    available way is to override the SUPER + LMB binding for this window alone.
--    The filter is by title rather than by class: both application windows share
--    the class "Crosshair X", so a class filter would catch the menu too.
-- ---------------------------------------------------------------------------

-- Window rules (paste into custom/rules.lua):

hl.window_rule({match = {title = "^__CROSSHAIR_OVERLAY$"}, pin = true, float = true, no_focus = true})


-- Drag and resize lockout (paste into custom/keybinds.lua):
--
-- no_focus in the rule already takes focus off the overlay, but the compositor
-- still allows dragging. Here SUPER + LMB for this window becomes a noop.

hl.bindf({title = "^__CROSSHAIR_OVERLAY$"}, "SUPER + mouse:272", hl.dsp.noop(), {mouse = true, description = "Crosshair X: forbid dragging the overlay"})
hl.bindf({title = "^__CROSSHAIR_OVERLAY$"}, "SUPER + mouse:273", hl.dsp.noop(), {mouse = true, description = "Crosshair X: forbid resizing the overlay"})
