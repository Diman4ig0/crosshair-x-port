Crosshair X bundle patches

app/out/main/index.js is a minified, obfuscated bundle (13 667 lines, 6 258
local identifiers of the _0x… form). It cannot be rewritten wholesale: it is the
only copy of the application logic, and any edit is lost on update.

So changes are made as targeted patches. Each one is described in patches.json
and applied by apply.py. Every patch has to carry a reason: why the Windows
strings had to be touched, and what stands in for them on Linux.

Rules

1. Minimal scope. A patch changes only what physically cannot work on Linux.
   Application logic is not rewritten.
2. A reason is mandatory. A patch without a reason field is not a patch, it is
   an edit by eye.
3. Idempotency. Re-applying must not break the bundle: the script checks whether
   a patch is already applied.
4. Verify after each patch. A patch after which the application does not start
   gets reverted.
5. An honest label. If a feature does not work after the patch the way it does
   on Windows, that goes in the status field — WORKS / PARTIALLY WORKS /
   NOT POSSIBLE ON THIS DISPLAY SERVER / NOT IMPLEMENTED YET. A patch must not
   pretend a capability appeared.

How to apply

    python3 patches/apply.py --check    # show only what needs changing
    python3 patches/apply.py            # apply
    python3 patches/apply.py --revert   # revert all applied patches

State is kept in patches/.applied.json.
