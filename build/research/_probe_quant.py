#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化：单格 0.7× 的分数增益 / tbest 是否被撼动 / 对对手的影响。"""
import json
import math
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LN15 = math.log(1.5)
RANK = os.path.join(ROOT, "build", "research", "_tmp_contest", "rank_6af1ca066bd0f9be379a6c84.json")
SNAPS = os.path.join(ROOT, "build", "research", "_tmp_hist", "radius_snaps.json")


def S(t, tb):
    return 100.0 if t <= tb else 100.0 / (1.0 + math.log(t / tb) / LN15)


r = json.load(open(RANK, encoding="utf-8"))
tb = [t["tbest"] for t in r["testcases"]]
rows = sorted(r["rows"], key=lambda z: -(z.get("score") or 0))
ours = None
for x in rows:
    ts = [e.get("time") for e in (x.get("result") or [])]
    team = (x.get("team") or {}).get("team_name") or ""
    if len(ts) == 8 and all(isinstance(v, (int, float)) for v in ts) and 1570 < ts[3] < 1575:
        ours = x
        break
ot = [e.get("time") for e in ours["result"]]
print("our row: rank=%s team=%s score=%s time=%s" % (
    ours["rank"], (ours["team"] or {}).get("team_name"), ours["score"], ours["create_time"]))
print("our times:", [round(v, 3) for v in ot])
print("tbest    :", [round(v, 4) for v in tb])
sc = [S(a, b) for a, b in zip(ot, tb)]
print("cellscore:", [round(v, 2) for v in sc], "avg", round(sum(sc) / 8, 3), " board", ours["score"])
print()

# 用户口径（AGENTS 基线）复算，作对照
BASE = [22.340, 15.937, 92.935, 1572.428, 1024.237, 592.768, 22.053, 14.697]
TB_OLD = [7.087, 5.350, 50.449, 223.071, 125.519, 112.717, 7.107, 5.177]
b = [S(a, c) for a, c in zip(BASE, TB_OLD)]
print("AGENTS baseline vs AGENTS tbest: avg=%.3f" % (sum(b) / 8), [round(v, 2) for v in b])
b2 = [S(a, c) for a, c in zip(BASE, tb)]
print("AGENTS baseline vs FRESH tbest : avg=%.3f" % (sum(b2) / 8), [round(v, 2) for v in b2])
print()

print("=== 0.7x on one cell (fresh tbest) ===")
print("%-3s %10s %10s %7s %8s %10s %8s %9s %10s %s" % (
    "cell", "our_us", "tbest_us", "ratio", "score", "0.7x_us", "newratio", "newscore", "d_avg", "tbest?"))
tot0 = sum(sc) / 8
for j in range(8):
    nt = ot[j] * 0.7
    nsc = S(nt, tb[j])
    d = (nsc - sc[j]) / 8
    hit = "改了!" if nt < tb[j] else "不变"
    print("%-3s %10.3f %10.4f %7.3f %8.2f %10.3f %8.3f %9.2f %+10.3f %s" % (
        "c%d" % (j + 1), ot[j], tb[j], ot[j] / tb[j], sc[j], nt, nt / tb[j], nsc, d, hit))
print()
print("all-8 0.7x  =>  avg %.2f -> %.2f  (+%.2f)" % (tot0, sum(S(ot[j] * 0.7, tb[j]) for j in range(8)) / 8,
                                                    sum(S(ot[j] * 0.7, tb[j]) for j in range(8)) / 8 - tot0))
print()

# 反向：如果我们在某格打出 0.7*tbest（攻击），tbest 被我们改写，对手掉多少
print("=== ATTACK: if we set tbest_c = 0.7 * old tbest (need to be 2-11x faster than now) ===")
lead = rows[0]
lt = [e.get("time") for e in lead["result"]]
print("%-3s %9s %9s %9s %9s %9s %9s" % ("cell", "our/us", "need_us", "gap_x", "leader_us", "lead0", "lead1"))
for j in range(8):
    nb = tb[j] * 0.7
    l0 = S(lt[j], tb[j])
    l1 = S(lt[j], nb)
    print("%-3s %9.3f %9.3f %9.2f %9.3f %9.2f %9.2f  (leader %.2f)" % (
        "c%d" % (j + 1), ot[j], nb, ot[j] / nb, lt[j], l0, l1, l0 - l1))
print()
if os.path.exists(SNAPS):
    d = json.load(open(SNAPS, encoding="utf-8"))
    print("snapshot times:", [time.strftime("%m-%d %H:%M", time.localtime(s["capturedAt"] / 1000))
                              for s in d["snapshots"]])
    print("tbest series per snapshot:")
    for s in d["snapshots"]:
        print("  ", time.strftime("%m-%d %H:%M", time.localtime(s["capturedAt"] / 1000)),
              [round(t.get("tbest"), 3) for t in s["testcases"]])
