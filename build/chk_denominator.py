# -*- coding: utf-8 -*-
import io, re
from fractions import Fraction as F

rows = io.open("build/shotlog.tsv", encoding="utf-8").read().splitlines()
hdr = rows[0].split("\t")
c2, c1, allrows = [], [], []
for r in rows[1:]:
    c = r.split("\t"); d = dict(zip(hdr, c))
    allrows.append(d)
    for tag, key in (("c1", "case1"), ("c2", "case2")):
        mm = re.search(r"prec=([0-9.]+)", d.get(key, "") or "")
        if mm:
            p = float(mm.group(1))
            (c2 if tag == "c2" else c1).append((d["variant"], p))

defn = [160, 320, 2400, 4800, 75, 150, 32]
print("case2 读数 %d 条 / case1 读数 %d 条" % (len(c2), len(c1)))
print("\n-- 各分母下'是否整数倍'的通过数（排除 p==0 与 p==1）--")
for D in defn:
    ok2 = [v for v, p in c2 if p not in (0.0, 1.0) and abs(p * D - round(p * D)) < 1e-9]
    ok1 = [v for v, p in c1 if p not in (0.0, 1.0) and abs(p * D - round(p * D)) < 1e-9]
    n2 = len([1 for v, p in c2 if p not in (0.0, 1.0)])
    n1 = len([1 for v, p in c1 if p not in (0.0, 1.0)])
    print("  D=%5d : case2 %2d/%2d    case1 %2d/%2d" % (D, len(ok2), n2, len(ok1), n1))

print("\n-- case2 全部非整非零读数（按 1/160 网格定位）--")
for v, p in c2:
    if p in (0.0, 1.0):
        continue
    g = p * 160
    print("  %-22s p=%-10g x160=%-10.4f 整=%s   x75=%-9.4f 整=%s"
          % (v, p, g, abs(g - round(g)) < 1e-9, p * 75, abs(p * 75 - round(p * 75)) < 1e-9))

print("\n-- 三个具体读数核对 --")
for v in ("v183", "v185", "v190", "v191", "v169", "v115"):
    hits = [d for d in allrows if d["variant"].startswith(v)]
    for d in hits:
        print("  %-22s %s | %s" % (d["variant"], d["case1"], d["case2"]))
