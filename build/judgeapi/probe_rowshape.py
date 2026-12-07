# -*- coding: utf-8 -*-
"""Exact sub-object shape of one ranking row."""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = json.loads(Path("build/judgeapi/raw/api_problems_6af1ca066bd0f9be379a6c84_ranking_Q_page-1_A_size-100.json").read_text(encoding="utf-8"))
r = d["rows"][0]
for k in ("user", "submitter", "team", "submission"):
    v = r.get(k)
    if isinstance(v, dict):
        print("%-11s %s" % (k, json.dumps(v, ensure_ascii=False)))
    else:
        print("%-11s %r" % (k, v))
print("\nscalar row fields: rank=%r score=%r status=%r submission_id=%r create_time=%r"
      % (r.get("rank"), r.get("score"), r.get("status"), r.get("submission_id"), r.get("create_time")))
print("\nhow many rows have submitter != user?  ",
      sum(1 for x in d["rows"] if (x.get("submitter") or {}).get("_id") != (x.get("user") or {}).get("_id")))
print("rows with team: %d/%d" % (sum(1 for x in d["rows"] if x.get("team")), len(d["rows"])))
