SECURITY REVIEW OF THE PORT
===========================

Crosshair X 15.5.6 ported to Linux. This document answers two questions: what the
port adds to the attack surface, and what it makes worse than the original.
Everything below comes from reading the unpacked bundle and measuring behaviour,
not from assumptions.


SHORT VERSION
-------------

The port adds almost nothing to the attack surface: six bundle edits, ten empty
stubs, a few build scripts. None of these grants access to files, the network, or
command execution.

The Chromium sandbox is enabled and renderers are isolated, visible via
/proc/<pid>/ns/pid. The --no-sandbox workaround remains available as an explicit
CROSSHAIR_X_NO_SANDBOX=1. It had to be added because of a zygote crash under
Steam, and although the crash stopped reproducing after a different change, the
cause was never identified.

Problems in the original itself, telemetry and no sanitiser library, are not
caused by the port, but they are worth closing regardless of the upstream
decision.


1. WHAT THE PORT CHANGES
------------------------

Bundle patches, 6 lines

  0001  scope the OS version check to win32
        Removes a guard, but on Linux it was always false and blocked startup.
        No real control is removed.

  0002  userData + "\\" + dir becomes path.join
        Fixes an incorrect path, improves behaviour.

  0003  split("\\").pop() becomes path.basename
        Same.

  0004  .ico to .png on Linux
        Cosmetic.

  0005  movable false, resizable false
        Cosmetic.

  0006  re-apply setIgnoreMouseEvents in show
        Cosmetic.

No patch adds network access, file reads, command execution, or permission
changes. Patch 0001 is the only one touching a check, and it does not bypass a
protection: it removes a false positive, because the Windows 10/11 check was
always false on Linux.

On 0001 specifically: that check declares supported systems, it does not protect
anything. Bypassing it means running the product on a platform the product itself
considers unsupported. For upstream, support for Linux should be an explicit
decision rather than a side effect of the port.

Stubs instead of native modules

Ten modules are replaced with empty objects. They do not extend the attack
surface: this is JavaScript running in the application's main process, which
already executes the bundle. The risk runs the other way. They silently disable
features, and a user may not notice something is missing.

  steamworks.js    Steamworks does not work. Workshop, achievements and
                   statistics are unavailable.
  wineventjs       active window detection does not work.
  winreg           Steam path detection does not work.
  cpgwinrt         the Game Bar extension is absent, correctly reported as such
  Discord, autostart, gamepad   do not work

There is no Steam achievement spoofing: the stub reports nothing, so an
achievement cannot be granted at all.

Scripts

run.sh, steam-launch.sh, install.sh, patches/apply.py and linux/tools/*.py are
ordinary build and launch scripts. They write only into the port directory and
the user's configuration, and root is not required.

Two files outside the working directory are touched, both manually and both
revertible:

  ~/.config/hypr/custom/rules.lua   the overlay window rule
  shortcuts.vdf                     the Steam shortcut entry

On npm install: the installer pulls dependencies from the network, and in
app/package.json some versions are given as ranges (^). Two builds in a row may
therefore get different versions. For a distribution it is better to pin versions
or build from the lockfile.


2. THE CHROMIUM SANDBOX
-----------------------

The sandbox is enabled by default, and each renderer has its own namespace, as
seen in /proc/<pid>/ns/pid.

Where the workaround came from

Launching from Steam crashed fatally, launching from a terminal did not:

    FATAL:zygote_host_impl_linux.cc(201)] Check failed: . : Invalid argument (22)
    ... electron exited with signal SIGTRAP

EINVAL (22) is a syscall error while setting up the zygote sandbox. The first fix
was to bypass it with --no-sandbox. That removed the crash but did not address
the cause, so it was not acceptable as an upstream solution.

What was ruled out

The Steam process was compared with a normal launch of the same application, and
no differences were found in anything comparable:

  process limits, /proc/<pid>/limits        identical
  NoNewPrivs, Seccomp, CapEff               identical
  namespaces mnt, pid, user, net, cgroup, uts  identical
  full Steam environment from /proc/<pid>/environ   application survives
  Steam LD_LIBRARY_PATH                     survives
  Steam overlay in LD_PRELOAD, 64-bit, it really does load   survives
  overlay and full Steam environment together           survives

The crash stopped reproducing after exactly one change: clearing the Steam
overlay out of LD_PRELOAD in steam-launch.sh.

No direct link between those two facts was established. There was one successful
Steam launch with the sandbox enabled and two crashes, and from a terminal with
the same overlay the application runs steadily. So the sandbox is left enabled and
the workaround is renamed CROSSHAIR_X_NO_SANDBOX=1, switched on explicitly.

Why it matters more here than usual

Even with a working sandbox the risk is elevated, because the application loads
remote content from the community while the renderer has many insertion points via
innerHTML.

Found in the bundle:

  innerHTML                   28 occurrences
  dangerouslySetInnerHTML     17 occurrences
  insertAdjacentHTML           1 occurrence

A crosshair model is stored as an SVG string, crosshairImage.drawing is
<svg ...>, the application accepts user images including .svg, and the community
serves models through an external API. So external data reaches a renderer that
has innerHTML insertion points.

There is no sanitiser library in the bundle, no DOMPurify or similar. Only a
variable named sanitizedDescription, meaning the sanitising is hand-rolled. For
SVG that is a known weak spot: bypasses via foreignObject, event handlers,
external links.

This is not a port finding but an original one. Still, the sandbox raises the cost
of such a bug from "renderer crashed" to "code executed", so the remote model to
DOM path is worth closing either way.

About the Steam failure

An EINVAL on the zygote is a Chromium bug, not a Crosshair X bug. It is worth
reporting upstream with a reproduction. What was ruled out while investigating is
in the list above.

An error in the log with the sandbox enabled

With the sandbox on, the log shows:

    ERROR:CONSOLE(2)] "Electron sandboxed_renderer.bundle.js script failed to run"
    ERROR:CONSOLE(2)] "TypeError: object null is not iterable"

In 2 of 5 renderers. All renderers are still isolated, both windows are created
and work, and the same error appears in a launch that is known to be working, so
it does not affect functionality.

With --no-sandbox the error is absent. I did not establish the exact cause,
presumably an incompatibility between the application's preload scripts and the
sandbox mode of Electron 31. It is only worth investigating if a link to
functionality turns up.

Steam hanging when the application is closed

A separate symptom: after the application is closed, the Steam window stops
responding. The logs show the application itself terminating cleanly
("Menu window on closed!", then Steam removes the process), so what hangs is the
code Steam injects into the process, the overlay.

The overlay is cleared from LD_PRELOAD in steam-launch.sh. A side effect: the
"wrong ELF class" errors disappear, because Steam was preloading both bitnesses of
the overlay and the 32-bit library failed to load into a 64-bit process five times
per launch.

pkill without -9 sends SIGTERM, which Steam handles and does not die from, which
is why it looks unkillable. No Steam process was ever observed in uninterruptible
state, D, so SIGKILL always works.


3. ORIGINAL ISSUES, UNRELATED TO THE PORT
-----------------------------------------

Both findings come from reading the bundle. The port neither causes nor worsens
them, but they are worth fixing if the changes go upstream.

Telemetry is not opt-in

The application sends data at startup to:

  65a8aba...@app.glitchtip.com/27891              error reports, GlitchTip/Sentry
  8yy0fp6ycd.execute-api.us-east-1.amazonaws.com    Amazon API Gateway, CloudEvents,
                                                   CustomImages, ShareLinks calls
  prtewjtjyleuiflelzdv.supabase.co                  community and auth
  bspfbogyzfukedorsgza.supabase.co                  community and auth
  g-11309.modapi.io                                 ModDB, mod metadata
  images.steamusercontent.com                      images, 125 references in code
  crosshairx.com, crosshairx.gg                    site and distribution

The port preserves this behaviour: telemetry goes to the same addresses as in the
Windows build. The problem is that a Linux user never consented to it. Making it
opt-in would be the sensible answer.

Remote content reaches the renderer

Described in section 2. Needs review, and the hand-rolled sanitising replaced with
a library.

The OS version check boundary

The Windows 10/11 check declares supported systems rather than protecting
something. It can be bypassed technically, but a decision about Linux support is
better made deliberately.


4. WHAT THE PORT DOES NOT DO
----------------------------

  - bypassing Steam DRM or licensing
  - spoofing or faking Steam achievements. The stub reports nothing, so there
    will be no achievement at all rather than a fake one
  - modifying game files, reading or writing their memory
  - injecting code into game processes
  - bypassing anti-cheat
  - intercepting game network traffic
  - adding telemetry of our own

What is ported is the application, a shell around a crosshair. Third-party games
are untouched.


5. CONCLUSION FOR UPSTREAM
--------------------------

The port adds almost nothing to the attack surface: six lines in the bundle, ten
empty stubs, a few build scripts. The Chromium sandbox is enabled.

Four things worth deciding on:

1. Close the remote model to innerHTML path. This is an original risk, not a port
   one: crosshair models arrive from outside as SVG strings, the renderer has
   dozens of innerHTML insertion points, and no sanitiser library is used. The
   sandbox is a second line of defence, not a substitute for this fix.

2. Investigate the zygote crash under Steam. It currently does not reproduce after
   clearing the overlay from LD_PRELOAD, but the cause is not proven: one
   successful launch with the sandbox, two crashes. If it returns,
   CROSSHAIR_X_NO_SANDBOX=1 brings the workaround back as a deliberate
   compromise.

3. Decide about telemetry. Nine external addresses, sent without consent. On an
   unsupported platform this is worth reconsidering in either direction.

4. Decide deliberately about the OS check. Patch 0001 bypasses the Windows 10/11
   check. Technically acceptable, but Linux support is a developer decision, not
   a consequence of the port.
