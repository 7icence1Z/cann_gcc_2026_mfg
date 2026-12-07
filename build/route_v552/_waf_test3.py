# -*- coding: utf-8 -*-
"""Is the 418 content-based or transient?  Repeat the same command with a gap."""
import sys
import pathlib
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import _devlab  # noqa: E402

CMD = "tail -3 /etc/hostname"
for k in range(4):
    try:
        r = _devlab.sh(CMD, timeout=60)
        print("try %d OK   -> %r" % (k, (r.get("out") or "").strip()[:40]))
    except Exception as exc:  # noqa: BLE001
        print("try %d FAIL -> %s" % (k, str(exc)[:30]))
    time.sleep(7)
print("---- now with a 1-char change, same shape ----")
for c in ["tail -3 /etc/hostname", "tail -2 /etc/hostname", "echo zz"]:
    try:
        r = _devlab.sh(c, timeout=60)
        print("OK   %-28s -> %r" % (c, (r.get("out") or "").strip()[:30]))
    except Exception as exc:  # noqa: BLE001
        print("FAIL %-28s -> %s" % (c, str(exc)[:30]))
    time.sleep(7)
