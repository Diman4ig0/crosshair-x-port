GNOME / MUTTER

NOT POSSIBLE ON THIS DISPLAY SERVER.

There is no configuration file here, and that is not an oversight.

The task is to make an ordinary application display above all windows and on all
GNOME workspaces. Mutter offers no such rule: a window lives on one workspace and
is overlapped by the windows of other workspaces.

What exists:

  - a GNOME Shell extension, which is what the always-on-top patterns are, but
    that is separate development work rather than configuration
  - a Wayland application can request a layer itself through layer-shell, but
    Electron does not implement that protocol, so the application does not use it

What is NOT offered here, and why:

  - "an extension that works around Mutter". That is a separate project with its
    own maintenance, GNOME updates and its own line of responsibility. Presenting
    it as part of the port would be dishonest: it is not verified and it is not
    within the scope of this work.
  - an XWayland workaround that force-sets _NET_WM_STATE_ABOVE and moves the
    window through X11. It does not make GNOME reliably "above all workspaces",
    while adding an XWayland dependency and breaking on updates.

Honest recommendation: on GNOME a complete port needs either an extension, or
layer-shell support in the application itself. The second one is a question for
the authors, and that is precisely why it is worth showing them this port.
