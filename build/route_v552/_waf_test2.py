# -*- coding: utf-8 -*-
"""Narrow down the WAF trigger: which of `test -f`, `||`, `grep -o`, `tail -3`, `tr` is blocked."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import _devlab  # noqa: E402

CASES = [
    "test -f /workspace/dsh/a2/driver2w && echo Y",
    "echo A || echo B",
    "echo A && echo B || echo C",
    "grep -o host /etc/hostname",
    "tail -3 /etc/hostname",
    "tr 'a' 'b' < /etc/hostname | head -1",
    "test -f /workspace/dsh/a2/driver2w && echo DONE",
    "ls /workspace/dsh/route_v552",
]
for t in CASES:
    try:
        r = _devlab.sh(t, timeout=60)
        print("OK   %-58s -> %r" % (t[:58], (r.get("out") or "").strip()[:50]))
    except Exception as exc:  # noqa: BLE001
        print("FAIL %-58s -> %s" % (t[:58], str(exc)[:30]))
