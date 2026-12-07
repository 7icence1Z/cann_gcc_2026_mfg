# -*- coding: utf-8 -*-
"""只重算已下载的 `nlin2.txt`（不碰机器）。"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
txt = (ROOT / "build" / "route_bd" / "nlin2.txt").read_text(encoding="utf-8", errors="replace")
evt, tag = {}, None
for line in txt.splitlines():
    m = re.search(r"@@ tag=(\S+)", line)
    if m:
        tag = m.group(1)
        continue
    if "verify=FAIL" in line or "rc=" in line and "rc=0" not in line:
        print("  !! %s" % line.strip())
    m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+) min=([\d.]+)", line)
    if m and tag:
        evt.setdefault(tag, []).append((float(m.group(1)), float(m.group(2))))
        tag = None

print("%-8s %6s %8s %8s %8s" % ("tag", "n", "min µs", "med µs", "三轮 min"))
res = {}
for base, m, b in (("c1", 75, 48), ("c2", 20, 20)):
    for n, s in ((512, "512"), (1024, "1k")):
        t = "%sn%s" % (base, s)
        for r in range(1, 4):
            for med, mn in evt.get("%s_r%d" % (t, r), []):
                res.setdefault(t, []).append((n, med, mn))
        rows = res.get(t, [])
        if not rows:
            print("%-8s 无读数" % t)
            continue
        print("%-8s %6d %8.3f %8.3f   %s" % (t, rows[0][0], min(r[2] for r in rows),
                                            min(r[1] for r in rows),
                                            " ".join("%.2f" % r[2] for r in rows)))
    a = res.get("%sn512" % base)
    c = res.get("%sn1k" % base)
    if a and c:
        w5 = min(r[2] for r in a)
        w1 = min(r[2] for r in c)
        slope = (w1 - w5) / 512.0
        print("   ⇒ %s: 截距 %.3f µs，斜率 %.2f ns/点（m=%d B=%d ⇒ 每核 %d 条）"
              % (base, w5 - slope * 512, slope * 1000, m, b, -(-m // b)))
