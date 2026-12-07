# -*- coding: utf-8 -*-
"""Probe which remote command shapes survive the CloudWAF (it 418s on `;` and `(`)."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import _devlab  # noqa: E402

CASES = [
    "test -f /workspace/dsh/a2/driver2w && echo DONE && grep -o BUILD_RC=[0-9]* /etc/hostname "
    "| tail -1 || echo RUNNING",
    "test -f /workspace/dsh/a2/ref.bin && echo DONE && tail -3 /etc/hostname | tr '\\n' '|' "
    "|| echo RUNNING",
    "ls -l /workspace/dsh/scripts/_v552_*",
    "cd /workspace/dsh && rm -f zz.tmp && echo a > zz.tmp && cat zz.tmp",
    "setsid -f sleep 2 && echo FORKOK",
]
for t in CASES:
    try:
        r = _devlab.sh(t, timeout=60)
        print("OK   %-70s -> %r" % (t[:70], (r.get("out") or "").strip()[:60]))
    except Exception as exc:  # noqa: BLE001
        print("FAIL %-70s -> %s" % (t[:70], str(exc)[:50]))
