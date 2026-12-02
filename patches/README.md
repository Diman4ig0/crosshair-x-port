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
3. Idempotency + transaction. Re-applying must not break the bundle: old/new
   anchor counts are checked per patch. ALL patches are staged in memory first;
   if any anchor is missing/ambiguous/both, nothing is written. Writes are
   atomic (temp + fsync + os.replace) and backups are keyed by relative path.
4. Verify after applying. A patch after which the application does not start
   gets reverted (`apply.py --revert` restores backups). `.applied.json` records
   applied ids and bundle hashes (not a per-patch state machine).
5. An honest label. If a feature does not work after the patch the way it does
   on Windows, that goes in the status field — WORKS / PARTIALLY WORKS /
   NOT POSSIBLE ON THIS DISPLAY SERVER / NOT IMPLEMENTED YET. A patch must not
   pretend a capability appeared.

How to apply

    python3 patches/apply.py --check    # show only what needs changing
    python3 patches/apply.py            # apply
    python3 patches/apply.py --revert   # revert all applied patches

`.applied.json` records ids + bundle hashes; backups live in patches/backup/.
