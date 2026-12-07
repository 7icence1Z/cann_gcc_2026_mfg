# -*- coding: utf-8 -*-
"""只看/收 `nlin` 已跑完的结果（扫点已由 `bd_nlin.py` 起在远端）。"""
import runpy
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

D = "/workspace/dsh/route_bd"
r = _devlab.sh("tail -24 %s/nlin.txt 2>/dev/null\n echo '--- done'\n ls %s/nlin.done 2>/dev/null" % (D, D))
print((r.get("out") or "")[:2500])
if "nlin.done" not in (r.get("out") or ""):
    print("(还没跑完)")
    sys.exit(2)
_devlab.get(D + "/nlin.txt", str(ROOT / "build" / "route_bd" / "nlin.txt"))
print("got nlin.txt")
