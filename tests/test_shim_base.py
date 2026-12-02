"""Node-level test for the shim base Proxy's `in` semantics."""

from __future__ import annotations

import subprocess
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
BASE = SRC / "linux" / "shims" / "_base" / "index.js"

CODE = r'''
const { createStub } = require(process.argv[1]);
const k = createStub("koffi");
if (!("types" in k)) process.exit(1);            // declared key
if ("totallyUnknown" in k) process.exit(2);      // must NOT claim capability
void k.totallyUnknown;                           // get trap injects it
if (!("totallyUnknown" in k)) process.exit(3);
const keys = [];
for (const key in k) keys.push(key);
if (!keys.includes("types") || !keys.includes("totallyUnknown")) process.exit(4);
const w = createStub("winreg");
if (!("HKLM" in w)) process.exit(5);             // constructor module's statics
if ("totallyUnknown" in w) process.exit(6);
process.stdout.write("ok");
'''


def test_has_is_truthful_and_vite_interop_survives():
    r = subprocess.run(["node", "-e", CODE, str(BASE)], cwd=SRC,
                       capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert r.stdout.strip() == "ok"
