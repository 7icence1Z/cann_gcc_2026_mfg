# -*- coding: utf-8 -*-
"""v540-plane 真机 A/B：与 v511 孪生（wr511_coretax_1135.txt 的 d0 列）逐格比。"""
import io
import re


def load(path):
    out = {}
    hashs = {}
    for ln in io.open(path, encoding="utf-8", errors="replace"):
        m = re.match(r"CELL fp16=(\d) n=(\d+)\s+m=(\d+)\s+K=(\d+)\s+fills=(\d+)\s+\| d0:\s*([\d.]+)", ln)
        if m:
            key = (int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)),
                   int(m.group(5)))
            out.setdefault(key, []).append(float(m.group(6)))
        h = re.match(r"HASH d0:(\S+)", ln)
        if h:
            hashs.setdefault(len(hashs), []).append(h.group(1))
    return out, hashs


base, bh = load("build/devlab/wr/wr511_coretax_1135.txt")
new, nh = load("build/devlab/wr/wr511_v540plane_1152.txt")

print("%-34s %9s %9s %8s" % ("cell (fp16,n,m,K,fills)", "v511", "v540", "delta"))
tot_b = tot_n = 0.0
for key in base:
    if key not in new:
        continue
    b = sum(base[key]) / len(base[key])
    n = sum(new[key]) / len(new[key])
    fp16, nn, m, K, fills = key
    tag = "minor" if (fp16 == 0 and 8 <= nn <= 4096) else "     "
    print("%-34s %9.2f %9.2f %+8.2f  %s" % ("%d/%d/%d/%d/%d" % key, b, n, n - b, tag))
    if fp16 == 0 and 8 <= nn <= 4096:
        tot_b += b
        tot_n += n
print("小 n fp32 臂合计: v511 %.2f  v540 %.2f  Δ %+.2f us" % (tot_b, tot_n, tot_n - tot_b))
print("\nHASH 行数: base=%d new=%d" % (len(bh), len(nh)))
if bh and nh:
    n0 = min(len(bh), len(nh))
    same = 0
    for i in range(n0):
        if bh[i][0] == nh[i][0]:
            same += 1
        else:
            print("  HASH 不一致 idx=%d base=%s new=%s" % (i, bh[i][0], nh[i][0]))
    print("HASH 相同 %d/%d" % (same, n0))
