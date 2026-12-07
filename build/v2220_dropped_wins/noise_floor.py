# -*- coding: utf-8 -*-
"""v2220 step 7 -- measure the judge's own noise floor from IDENTICAL code.

Any package fired twice is a controlled A/A experiment: same kernel bytes, same
tbest, so the only difference is the wall clock.  The per-cell spread of those
pairs is the smallest effect one single shot can prove.
"""
import io
import json
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan")
P = json.load(io.open(os.path.join(OUT, "plat2.json"), encoding="utf-8"))

bypkg = defaultdict(list)
for sid, r in P.items():
    if len(r["ts"]) != 8:
        continue
    bypkg[r["pkg"]].append(r)

print("A/A pairs (identical kernel, two shots) -- per-cell relative spread")
print("%-24s %-17s %-17s %s" % ("package", "shot A", "shot B", "per-cell B/A-1"))
print("-" * 122)
worst = [0.0] * 8
rows = []
for p, rs in sorted(bypkg.items()):
    rs.sort(key=lambda r: r["create"])
    for a, b in zip(rs, rs[1:]):
        ds = []
        for i in range(8):
            x, y = a["ts"][i], b["ts"][i]
            if isinstance(x, (int, float)) and isinstance(y, (int, float)) \
               and a["stat"][i] == "Pass" and b["stat"][i] == "Pass":
                d = (y / x - 1.0) * 100.0
                ds.append(d)
                worst[i] = max(worst[i], abs(d))
            else:
                ds.append(None)
        rows.append((p, a["create"][5:16], b["create"][5:16], ds))
        print("%-24s %-17s %-17s %s" % (
            p[:24], a["create"][5:16], b["create"][5:16],
            " ".join("%+6.2f%%" % d if d is not None else "   -   " for d in ds)))

print()
print("worst |delta| seen on identical code, per cell:")
for i in range(8):
    print("  c%d  %.2f%%" % (i + 1, worst[i]))
