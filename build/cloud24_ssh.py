# -*- coding: utf-8 -*-
"""千域云 SSH 重试包装：sshd 在高负载下会间歇 banner/flap，这里退避重试。"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path("2_roxy/qianyucloud").resolve()))
import np as cloud  # noqa: E402


def run(cmd, timeout=120, tries=8, pause=15.0, quiet=False):
    last = None
    for i in range(tries):
        try:
            rc, out, err = cloud.run(cmd, timeout)
            return rc, out, err
        except Exception as exc:                      # noqa: BLE001
            last = f"{type(exc).__name__}: {str(exc)[:90]}"
            if not quiet:
                print(f"[ssh] try {i + 1}/{tries} {last}", flush=True)
            time.sleep(pause)
    raise RuntimeError("ssh failed after %d tries: %s" % (tries, last))


if __name__ == "__main__":
    rc, out, err = run(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 180)
    print(out.rstrip())
    if err.strip():
        print("--- stderr ---")
        print(err.rstrip())
    print("----- rc=%d -----" % rc)
