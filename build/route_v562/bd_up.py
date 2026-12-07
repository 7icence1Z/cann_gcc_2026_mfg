# -*- coding: utf-8 -*-
"""把某个已有包挂到 devlab 上编一遍并装好（不改它的任何源码）。

用法：python -B build/route_v562/bd_up.py <包名> [<包名> ...]
"""
import importlib.util
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))

_spec = importlib.util.spec_from_file_location(
    "ra", str(ROOT / "build" / "route_v552" / "run_ab.py"))
ra = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ra)


def main(names):
    with ra.lock.held("bd-up"):
        ra.ensure_scripts()
        for name in names:
            p = subprocess.run(
                [sys.executable, "-B",
                 str(ROOT / "build" / "devlab" / "harness" / "h60_upload.py"), name],
                cwd=str(ROOT), capture_output=True, text=True,
                encoding="utf-8", errors="replace")
            print("upload %s rc=%d %s" % (name, p.returncode,
                                          (p.stdout or "").strip().splitlines()[-1:]), flush=True)
    for name in names:
        if not ra.build_one(name):
            print("BUILD LAUNCH FAILED %s" % name, flush=True)
            return 1
    ok = True
    for name in names:
        if not ra.poll_one(name):
            ok = False
    for name in names:
        if not ra.install_one(name):
            ok = False
    print("ALL_OK=%s" % ok, flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
