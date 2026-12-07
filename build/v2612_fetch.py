# -*- coding: utf-8 -*-
"""Fetch raw judge JSON for a submission id and store it under build/v2612_checks/."""
import importlib.util
import json
import sys
from pathlib import Path

r = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cj", r / "tools/cannjudge.py")
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)

sid = sys.argv[1] if len(sys.argv) > 1 else "6b151c8e85ad43bbe0a2e88d"
raw = cj.request("GET", "/api/submissions/" + sid)
out = r / "build" / "v2612_checks"
out.mkdir(parents=True, exist_ok=True)
(out / ("judge_raw_%s.json" % sid)).write_bytes(json.dumps(raw, ensure_ascii=False, indent=2).encode("utf-8"))

res = raw.get("result") or []
brief = {
    "sid": sid,
    "status": raw.get("status"),
    "score": raw.get("score"),
    "result_count": len(res),
    "rows": [
        {
            "index": i,
            "verdict": x.get("testcase_status"),
            "precision_ratio": x.get("precision_ratio"),
            "time_us": x.get("time"),
            "msg_head": (x.get("msg") or "")[:200],
        }
        for i, x in enumerate(res)
    ],
}
(out / ("judge_brief_%s.json" % sid)).write_bytes(json.dumps(brief, ensure_ascii=False, indent=2).encode("utf-8"))
print(json.dumps(brief, ensure_ascii=False, indent=2))
