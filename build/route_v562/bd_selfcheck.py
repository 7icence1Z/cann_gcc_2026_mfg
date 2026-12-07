# -*- coding: utf-8 -*-
"""收尾自检：远端 NPU 锁、是否有我的 driver 残留、b6/cliff 产物是否落盘。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = """ls /workspace/dsh/npu.lock 2>/dev/null
echo "--- procs:"
pgrep -a driver2w 2>/dev/null
echo "--- files:"
ls -l /workspace/dsh/route_bd/cliff.txt /workspace/dsh/route_bd/cliff.done /workspace/dsh/route_bd/fx/cliff_m75n4k/ref.bin 2>/dev/null
"""
print(_devlab.sh(SH).get("out"))
for f in ("cliff.txt", "curve.csv", "REPORT.md"):
    p = ROOT / "build" / "route_bd" / f
    print("%-12s %6d B" % (f, p.stat().st_size if p.exists() else -1))
