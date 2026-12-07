# -*- coding: utf-8 -*-
"""Cross-check contest.problems[] against GET /api/problems/contest/<cid>."""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
C = json.loads(Path("build/judgeapi/raw/api_contests_6aed4926a5348dcef5dd8d0c.json").read_text(encoding="utf-8"))
P = json.loads(Path("build/judgeapi/raw/api_problems_contest_6aed4926a5348dcef5dd8d0c.json").read_text(encoding="utf-8"))
cids = [str(x.get("problem_id")) for x in (C.get("problems") or [])]
print("contest.problems[] = %d entries" % len(cids))
print("endpoint returned    = %d problems\n" % len(P))
print("  %-26s %-6s %-24s %5s %5s %5s %5s %s"
      % ("_id", "ID", "name", "total", "rank", "diff", "iter", "title"))
for p in P:
    print("  %-26s %-6s %-24s %5s %5s %5s %5s %s"
          % (p.get("_id"), p.get("ID"), p.get("name"), p.get("total_testcase_count"),
             p.get("ranking_testcase_count"), p.get("difficulty"), p.get("iterations"),
             p.get("title")))
got = set(str(p.get("_id")) for p in P)
print("\n  ids in contest.problems but NOT returned: %s" % [c for c in cids if c not in got])
print("  ids returned but NOT in contest.problems : %s" % [g for g in got if g not in cids])
for p in P:
    print("\n  --- %s (%s) score_mode=%s use_baseline=%s ranking_submission_mode=%s"
          % (p.get("name"), p.get("title"), p.get("score_mode"), p.get("use_baseline"),
             p.get("ranking_submission_mode")))
    tc = p.get("testcases") or []
    ids = []
    for t in tc:
        v = t.get("testcase_id") if isinstance(t, dict) else t
        ids.append(v.get("ID") if isinstance(v, dict) else v)
    print("      testcases[] %d: %s" % (len(tc), ids))
