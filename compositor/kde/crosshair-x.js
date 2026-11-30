// Crosshair X overlay for KDE Plasma / KWin 6.
//
// STATUS: PARTIALLY WORKS. Written from the KWin documentation, NOT tested.
// The only compositor verified in this port is Hyprland.
//
// Installing:
//   1. Settings -> System -> Desktop Management -> Scripts
//   2. "Add from file..." and pick this file
//   3. Enable the script
//   Or from a console:
//     qdbus6 org.kde.KWin /Scripting loadScript crosshair-x.js
//
// Known limitation: KWin has no built-in rule for "above all workspaces".
// keepAbove holds the window above the windows of the CURRENT desktop, but on
// switching to another desktop the window stays where it was. Below it is
// marked what to check first if someone wants to take this to WORKS.

function init() {
    // clientAdded fires for every new window.
    workspace.clientAdded.connect(function (client) {
        if (!client || !client.caption) {
            return;
        }
        if (client.caption !== "__CROSSHAIR_OVERLAY") {
            return;
        }
        applyOverlay(client);
    });
}

function applyOverlay(client) {
    // Above the windows of its desktop.
    client.keepAbove = true;
    client.minimizable = false;
    client.closable = false;

    // No border, and no way to move the window with the mouse.
    client.noBorder = true;
    // client.moveable = false;   // uncomment if KWin supports it

    // TO CHECK: whether the window has to be moved to the active desktop when
    // that changes. A likely implementation:
    //
    //   workspace.currentWorkspaceChanged.connect(function () {
    //       if (client.desktop !== workspace.currentDesktop) {
    //           workspace.clientActivated... // no such API
    //           // in KWin 6 moving a window: client.moveToWorkspace? or
    //           // workspace.activeWindow / windowContainer
    //       }
    //   });
    //
    // Without that, the crosshair stays on the desktop where it was created,
    // which is the difference between PARTIALLY WORKS and WORKS.
}

init();
