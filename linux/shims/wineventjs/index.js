// Stub for the Windows module `wineventjs`, Linux port of Crosshair X.
//
// The path to the shared stub code is relative on purpose: npm creates a symlink
// for a file: dependency in node_modules, and Node resolves require from the
// real package path rather than from the symlink location, so the cx-shim-base
// package name is not found from there.
module.exports = require("../_base").createStub("wineventjs");
