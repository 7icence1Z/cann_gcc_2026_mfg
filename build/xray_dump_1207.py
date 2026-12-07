# -*- coding: utf-8 -*-
"""Dump the FULL result array (all 15 testcases) of a submission, read-only.

Usage: python -B build/xray_dump_1207.py <sid> [<sid2> ...]
"""
import json
import sys

sys.path.insert(0, "tools")
import cannjudge as cj

for sid in sys.argv[1:]:
    dd = cj.request("GET", "/api/submissions/%s" % sid)
    dd = dd.get("data", dd)
    print("=" * 120)
    print("sid=%s time=%s status=%s judge_revision=%s"
          % (sid, dd.get("create_time"), dd.get("status"), dd.get("judge_revision")))
    res = dd.get("result") or []
    print("n_result=%d" % len(res))
    for i, it in enumerate(res, 1):
        print(" case %-2d | status=%-12s time=%s prec=%s best=%s score=%s type=%s"
              % (i, it.get("testcase_status"), it.get("time"), it.get("precision_ratio"),
                 it.get("best_time"), it.get("score"), it.get("type")))
    # keys available once (for schema discovery)
    if res:
        print("keys:", sorted(res[0].keys()))
