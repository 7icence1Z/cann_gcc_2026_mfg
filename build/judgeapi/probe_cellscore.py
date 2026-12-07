# -*- coding: utf-8 -*-
"""What does result[j].score hold in ranking rows vs in /api/submissions/<sid>?

Usage: python -X utf8 -B build/judgeapi/probe_cellscore.py
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
R = Path("build/judgeapi/raw/api_problems_6af1ca066bd0f9be379a6c84_ranking_Q_page-1_A_size-100.json")
d = json.loads(R.read_text(encoding="utf-8"))
print("== ranking rows: result[j].score values ==")
for r in d["rows"][:4]:
    nm = ((r.get("team") or {}).get("team_name") or (r.get("user") or {}).get("nickname"))
    print("  rank %-3s %-16s row.score=%-8s cells=%s"
          % (r.get("rank"), nm[:16], r.get("score"),
             [c.get("score") for c in (r.get("result") or [])]))
zero = sum(1 for r in d["rows"] for c in (r.get("result") or []) if c.get("score") == 0)
tot = sum(len(r.get("result") or []) for r in d["rows"])
print("  cells with score==0: %d/%d" % (zero, tot))

print("\n== submission body: result[j].score ==")
S = Path("build/judgeapi/raw/api_submissions_6b07068c85ad43bbe0658308.json")
s = json.loads(S.read_text(encoding="utf-8"))
print("  " + str([c.get("score") for c in (s.get("result") or [])]))
print("  top-level 'score' key present? %s" % ("score" in s))
print("  top-level 'theory_score' = %r" % (s.get("theory_score"),))
