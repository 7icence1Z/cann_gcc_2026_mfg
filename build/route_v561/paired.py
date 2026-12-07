# -*- coding: utf-8 -*-
"""按**同一 pair 内的配对差**复核 bare.log（比"各自 6 个 median 的中位数"更抗漂移）。

用法：python -B build/route_v561/paired.py
"""
import io
import re
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
p = "build/route_v561/bare.log"
txt = io.open(p, encoding="utf-8", errors="replace").read()

evt = defaultdict(dict)   # (f, pair) -> arm -> median
wall = defaultdict(dict)
ver = defaultdict(set)
cur = None
outbin = []
for line in txt.splitlines():
    m = re.match(r"@@ p=(\d+) f=(\d+) arm=(\w+)", line)
    if m:
        cur = (int(m.group(2)), int(m.group(1)), m.group(3))
        continue
    m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+) min=([\d.]+) mean=([\d.]+) max=([\d.]+)", line)
    if m and cur:
        evt[(cur[0], cur[1])][cur[2]] = float(m.group(1))
        evt[(cur[0], cur[1])][cur[2] + "_min"] = float(m.group(2))
        continue
    m = re.search(r"per_rep_us=([\d.]+)", line)
    if m and cur:
        wall[(cur[0], cur[1])][cur[2]] = float(m.group(1))
        continue
    m = re.search(r"RUN rc=(\d+) verify=(\S+) mismatches=(\d+)/(\d+)", line)
    if m and cur:
        ver[(cur[0], cur[2])].add(m.group(2))
        continue
    m = re.match(r"\s+f=(\d) arm=(\w) p=(\d) ([0-9a-f]{32})", line)
    if m:
        outbin.append((int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)))

print("== verify（臂身份的内建证据）==")
for k in sorted(ver):
    print("  fx%d %s -> %s" % (k[0], k[1], ",".join(sorted(ver[k]))))

print("\n== 逐 pair 的 event median（µs）==")
print("  %-6s %-4s %8s %8s %8s %8s" % ("fx/pair", "arm", "A", "V", "B", "S"))
for f in (1, 2):
    pairs = sorted(k[1] for k in evt if k[0] == f)
    for pr in pairs:
        d = evt[(f, pr)]
        print("  fx%d/%-2d %-4s %8.3f %8.3f %8.3f %8.3f"
              % (f, pr, "", d.get("A", float("nan")), d.get("V", float("nan")),
                 d.get("B", float("nan")), d.get("S", float("nan"))))

print("\n== 配对差（同 pair 内相减，再取中位数）==")
for f in (1, 2):
    for a, b, label in (("V", "A", "V−A 老核真做活 vs 空转"),
                        ("B", "A", "B−A 极简核(单核) vs 老核空转"),
                        ("B", "V", "B−V 极简 vs 老结构同做活"),
                        ("S", "V", "S−V 老路全活 vs 老结构最小入口")):
        ds = []
        for pr in sorted(k[1] for k in evt if k[0] == f):
            d = evt[(f, pr)]
            if a in d and b in d:
                ds.append(d[a] - d[b])
        if not ds:
            continue
        ds_s = sorted(ds)
        n = len(ds_s)
        med = ds_s[n // 2] if n % 2 else 0.5 * (ds_s[n // 2 - 1] + ds_s[n // 2])
        pos = sum(1 for x in ds if x > 0)
        print("  fx%d %-38s n=%d med=%+8.3f  符号 +%d/-%d  值=%s"
              % (f, label, n, med, pos, n - pos, " ".join("%+.2f" % x for x in ds)))

print("\n== OUTBIN 指纹（同一臂 6 个 pair 应逐字节相同）==")
bya = defaultdict(set)
for f, arm, pr, h in outbin:
    bya[(f, arm)].add(h)
for k in sorted(bya):
    hs = sorted(bya[k])
    print("  fx%d %s  唯一值=%d  %s" % (k[0], k[1], len(hs), hs[0][:16] + ("…" if len(hs) == 1 else " +" + str(len(hs)))))
