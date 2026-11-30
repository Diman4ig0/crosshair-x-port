# crosshairx-cursor-adapter

Makes the custom cursor feature of Crosshair X work on Linux.

## What problem it solves

Crosshair X changes the system cursor through the Win32 call `SetSystemCursor`,
which needs FFI into `user32.dll`. On Linux that FFI is not available, so the
feature is inert: you pick a cursor in the interface, the application writes the
file to disk, and nothing happens.

## What it does instead

It does not patch the application and does not intercept its calls. It watches
what the application writes, converts it, and hands it to the compositor.

A Wayland client cannot replace the system cursor itself — the cursor belongs to
the compositor — but a cursor theme can be handed to it, which is what this does.

    apply a custom cursor in the Crosshair X interface
      the application writes
      ~/.config/CrosshairX/CustomCursors/custom-cursor-<id>.cur
      this tool notices, converts those files into an Xcursor theme, and applies
      it through gsettings and hyprctl

    reset the cursor in the same interface
      the application clears its store but leaves the files behind
      this tool restores the theme that was active before

That asymmetry is the reason the store file is the trigger rather than the
files. Watching the directory cannot see a reset, because a reset deletes
nothing.

## Two directories, both real

    ~/.config/CrosshairX/CustomCursors/     where the application writes .cur files
    ~/.config/Crosshair X/                  electron userData, holds the store
                                            (note the space in "Crosshair X")

The application derives the first from `app.getPath("appData")`, which on Linux
is `~/.config`, with the segment `CrosshairX` and no space. The second is
`userData`. They are different directories and conflating them is easy.

## Build and install

    cd linux/cursor-adapter
    go build -o ~/.local/bin/crosshairx-cursor-adapter .

Standard library only. It builds offline, no module downloads.

## Use

    crosshairx-cursor-adapter watch          follow the application
    crosshairx-cursor-adapter apply          convert and apply once
    crosshairx-cursor-adapter list           show what the application has written
    crosshairx-cursor-adapter inspect FILE   describe one .cur file
    crosshairx-cursor-adapter selftest       colour probe, see below
    crosshairx-cursor-adapter restore        put back the previous theme

Flags: `-size` (nominal size registered with the compositor, default 32),
`-sizes` (nominal sizes embedded in every file, default
`16,20,24,28,32,40,48,64,96,128`), `-icons` (write the theme to one location
only), `-dry` (convert and write files, do not touch the compositor), `-force`
(apply every `.cur` in the directory, ignoring the store), `-quiet`.

Flags may be given before or after the command.

## Running it as a service

    install -Dm644 crosshairx-cursor-adapter.service \
      ~/.config/systemd/user/crosshairx-cursor-adapter.service
    systemctl --user daemon-reload
    systemctl --user enable --now crosshairx-cursor-adapter

Not enabled by the port installer, on purpose: see the conflict below.

## Conflict with mousex-adapter

If `mousex-adapter.service` is active, it also writes `cursor-theme` in gsettings
and calls `hyprctl setcursor`. Two tools doing that will overwrite each other —
last writer wins, and which one that is depends on timing. This tool detects the
other one and warns, but it cannot coordinate with it.

Run one or the other, not both, unless you make them cooperate.

## Verifying it worked

Screenshots do not help: `grim` and `hyprshot` capture the compositor layers and
the cursor is drawn separately, so a before/after comparison is identical.

What works:

    crosshairx-cursor-adapter selftest

installs a theme where every cursor name is a different bright colour. Point the
pointer at a window border, over text, over a link: the colour tells you which
name the compositor asked for, and whether it came from the theme or fell back.

The file format can also be checked independently:

    xcur2png -d /tmp/frames -c - ~/.icons/crosshairx-<hash>/cursors/left_ptr

`xcur2png` uses libXcursor's own codec, so exit 0 with one PNG per size is
evidence the writer is byte-correct.

## Notes on the format

A `.cur` here is 22 bytes of header plus a PNG. Offsets:

    0   uint16  reserved
    2   uint16  type, 1 cursor or 2 icon; the application writes 2
    4   uint16  entry count
    6   uint8   width   (0 means 256)
    7   uint8   height  (0 means 256)
    8   uint8   colour count
    9   uint8   reserved
    10  uint16  hotspot x
    12  uint16  hotspot y
    14  uint32  payload size
    18  uint32  payload offset, always 22
    22  PNG

Two traps were hit while writing this, both from the Xcursor side and both
inherited from the Mouse X adapter:

The Xcursor image chunk header is **36 bytes and every field is 32-bit**,
including width, height, hotspot and delay. `XcursorChunkInfo` is widely quoted
as using uint16 for the geometry, which yields a 28 byte header and a corrupt
file. Verified on Adwaita: `88 + 36 + 24*24*4 == 2428`, exactly where the second
TOC entry points.

Pixels are native uint32, so on a little-endian host they land in the file as
B,G,R,A bytes, in top-down row order — the opposite of the bottom-up DIB a `.ani`
file uses.

## Names

Hyprland asks for `col-resize` and `row-resize`, not `ew-resize`/`ns-resize`, and
it picks a resize cursor by which border edge or corner the pointer is over
rather than by direction. So `left_side`, `right_side`, `top_side`,
`bottom_side` and the four corner names all have to exist. A theme that defines
only the canonical names is rejected outright.

Every state gets the same set of nominal sizes, with the picture fitted to each.
Generating sizes as whole multiples of the source would give each state a
different ladder, and a request that misses falls back to the nearest available —
visible as a cursor that looks small next to the others.

## Where the theme is written

    /usr/share/icons          needs root, usually skipped with a warning
    ~/.local/share/icons
    ~/.icons                  observed to be the one that actually takes effect

Hyprcursor scans all three. On this machine a theme reachable only through
`~/.local/share/icons` was ignored while the same files through `~/.icons` took
effect, so it writes everywhere it can.

## Reset

The theme name embeds a digest of its contents. Hyprcursor caches a theme by
name and does not re-read the files when `setcursor` is called again with the
same name, so a fixed name would hide every update. A fresh name per change
avoids needing a compositor restart.
