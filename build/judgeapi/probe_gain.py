# -*- coding: utf-8 -*-
"""Marginal value of improving each cell, using the platform-verified formula.

Every number here is computed with the four steps the project mandates
(ratio -> /ln1.5 -> +1 -> 100/) and then differenced; never by multiplying a
slope.  Cell times are our own row in the ranking snapshot; tbest comes from the
same snapshot's testcases[], so both ends are from the same instant.

Usage: python -X utf8 -B build/judgeapi/probe_gain.py [<ranking.json>] [--me TEAM]
"""
import json
import math
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
args = sys.argv[1:]
F = Path("build/judgeapi/raw/api_problems_6af1ca066bd0f9be379a6c84_ranking_Q_page-1_A_size-100.json")
if args and not args[0].startswith("--"):
    F = Path(args[0])
ME = args[args.index("--me") + 1] if "--me" in args else "说的道理"
LN15 = math.log(1.5)
d = json.loads(F.read_text(encoding="utf-8"))
TB = [float(t["tbest"]) for t in d["testcases"]]


def nm(r):
    return ((r.get("team") or {}).get("team_name")
            or (r.get("user") or {}).get("nickname") or "")


mine = next(r for r in d["rows"] if nm(r) == ME)
cur = []
for j, c in enumerate(mine["result"]):
    t = c.get("time")
    cur.append(float(t) if isinstance(t, (int, float)) and t > 0 else None)


def cs(ratio):
    return 100.0 / (1.0 + math.log(ratio) / LN15)


print("me = %s   platform score = %s   rank = %s" % (ME, mine.get("score"), mine.get("rank")))
print("our score recomputed = %.4f\n" % (sum(cs(cur[j] / TB[j]) for j in range(8)) / 8.0))

TGT = (3.0, 2.5, 2.0, 1.5, 1.2, 1.1)
print("## 每格当前值 + 修到 target× 时的均分增量（8 格等权）")
hdr = "  %-4s %9s %9s %8s %9s " % ("cell", "tbest", "mine", "cur x", "cur 分")
hdr += " ".join("%9s" % ("->%.1fx" % t) for t in TGT)
print(hdr)
tot_now = sum(cs(cur[j] / TB[j]) for j in range(8)) / 8.0
for j in range(8):
    if cur[j] is None:
        print("  c%-3d %9.3f %9s" % (j + 1, TB[j], "-"))
        continue
    r0 = cur[j] / TB[j]
    row = "  c%-3d %9.3f %9.3f %8.3f %9.3f " % (j + 1, TB[j], cur[j], r0, cs(r0))
    for t in TGT:
        if t >= r0:
            row += "%9s" % "-"
        else:
            row += "%9.2f" % ((cs(t) - cs(r0)) / 8.0)
    print(row)

print("\n## 达标线：把均分从 %.2f 推到 X 需要哪些单格动作" % tot_now)
for X in (34, 35, 36, 40):
    need = (X - tot_now) * 8
    best = None
    for j in range(8):
        r0 = cur[j] / TB[j]
        # smallest ratio r such that cs(r)-cs(r0) >= need
        lo, hi = 1.0, r0
        for _ in range(200):
            mid = (lo + hi) / 2
            if cs(mid) - cs(r0) >= need:
                lo = mid
            else:
                hi = mid
        cand = (lo, j)
        if best is None or lo < best[0]:
            best = cand
    if best:
        print("  均分 %.2f（+%.2f）最便宜的单格 = c%d：%.3f× -> %.3f×（%.1f -> %.1f µs）"
              % (X, X - tot_now, best[1] + 1, cur[best[1]] / TB[best[1]], best[0],
                 cur[best[1]], best[0] * TB[best[1]]))
