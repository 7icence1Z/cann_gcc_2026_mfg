# -*- coding: utf-8 -*-
"""看 `b6` 扫点的进度 / 收日志。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

D = "/workspace/dsh/route_bd"
r = _devlab.sh("tail -4 %s/b6.log 2>/dev/null\n grep -c '^@@' %s/b6.txt 2>/dev/null\n ls %s/b6.done 2>/dev/null"
               % (D, D, D))
out = (r.get("out") or "").strip()
print(out)
if "b6.done" in out:
    _devlab.get(D + "/b6.txt", str(ROOT / "build" / "route_bd" / "b6.txt"))
    print("== got b6.txt ==")
    txt = (ROOT / "build" / "route_bd" / "b6.txt").read_text(encoding="utf-8", errors="replace")
    import re
    evt, tag = {}, None
    for line in txt.splitlines():
        m = re.search(r"@@ tag=(\S+)", line)
        if m:
            tag = m.group(1)
            continue
        if "verify=FAIL" in line:
            print("  !! %s" % line.strip())
        m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+) min=([\d.]+)", line)
        if m and tag:
            evt.setdefault(tag, []).append((float(m.group(1)), float(m.group(2))))
            tag = None
    print("%-14s %8s %8s %s" % ("tag", "min µs", "med µs", "三轮 min"))
    for cell in ("c1", "c7"):
        for b in (3, 6):
            ws = []
            for rr in range(1, 4):
                ws += evt.get("%s_r%d_B%d" % (cell, rr, b), [])
            if ws:
                print("%-14s %8.3f %8.3f   %s"
                      % ("%s_B%d" % (cell, b), min(x[1] for x in ws), min(x[0] for x in ws),
                         " ".join("%.2f" % x[1] for x in ws)))
