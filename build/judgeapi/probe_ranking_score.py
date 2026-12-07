# -*- coding: utf-8 -*-
"""Verify the platform's score formula from published ranking data (local only).

Hypothesis H (ours, from AGENTS.md §2):
    score_c = 100 / (1 + ln(t_c / tbest_c) / ln 1.5)
    problem score = mean over the scored testcases

The ranking payload carries BOTH the platform's own `rows[i].score` and the
per-cell `rows[i].result[j].time` plus `testcases[j].tbest`, so the formula can
be checked numerically instead of assumed.

Usage: python -X utf8 -B build/judgeapi/probe_ranking_score.py [<ranking.json>]
"""
import json
import math
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
F = Path(sys.argv[1] if len(sys.argv) > 1 else
         "build/judgeapi/raw/api_problems_6af1ca066bd0f9be379a6c84_ranking_Q_page-1_A_size-100.json")
d = json.loads(F.read_text(encoding="utf-8"))
rows = d["rows"]
TB = [float(t["tbest"]) for t in d["testcases"]]
LN15 = math.log(1.5)


def cell_score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def score_row(r, mode):
    vals = []
    for j, c in enumerate(r.get("result") or []):
        if j >= len(TB):
            break
        t = c.get("time")
        ok = isinstance(t, (int, float)) and t > 0 and c.get("testcase_status") == "Pass"
        if ok:
            vals.append(cell_score(float(t), TB[j]))
        elif mode == "zero":
            vals.append(0.0)
        elif mode == "skip":
            pass
    if mode == "skip":
        return sum(vals) / len(TB) if TB else 0.0
    return sum(vals) / len(TB) if TB else 0.0


print("%-28s %-9s %8s %8s %8s %8s" % ("file", "mode", "maxres", "meanres", "n", "within0.02"))
print("%-28s" % F.name, end=" ")
for mode in ("zero", "skip"):
    res = []
    for r in rows:
        s = r.get("score")
        if not isinstance(s, (int, float)):
            continue
        res.append(score_row(r, mode) - float(s))
    n = len(res)
    mx = max(abs(x) for x in res)
    mean = sum(res) / n
    good = sum(1 for x in res if abs(x) <= 0.02)
    print("| %-6s %8.4f %8.4f %8d %8d" % (mode, mx, mean, n, good), end=" ")

print("\n\n## per-row detail (mode=zero)")
print("  %3s %-20s %8s %8s %8s %6s" % ("#", "name", "api", "calc0", "calcS", "nPass"))
for r in rows:
    nm = ((r.get("team") or {}).get("team_name") or (r.get("user") or {}).get("nickname") or "")
    npass = sum(1 for c in (r.get("result") or []) if c.get("testcase_status") == "Pass")
    print("  %3s %-20s %8s %8.3f %8.3f %6d"
          % (r.get("rank"), nm[:20], r.get("score"), score_row(r, "zero"), score_row(r, "skip"), npass))
