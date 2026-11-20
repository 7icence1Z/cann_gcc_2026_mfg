import sys, json, importlib.util
sys.path.insert(0, "tools")
import cannjudge as cj
PID = "6af1ca066bd0f9be379a6c84"
paths = [
    "/api/problems/%s/submissions?page=1" % PID,
    "/api/submissions?problemId=%s&page=1" % PID,
    "/api/submissions?problem_id=%s&page=1" % PID,
    "/api/problems/%s/last-submission" % PID,
]
for p in paths:
    try:
        r = cj.request("GET", p)
    except SystemExit:
        raise
    except Exception as e:
        print("ERR", p, repr(e)[:120]); continue
    rows = r.get("rows") or r.get("data") or r.get("list") or r
    print("== ", p, " keys=", list(r)[:10] if isinstance(r, dict) else type(rows))
    if isinstance(rows, list):
        print("   n =", len(rows))
        for it in rows[:12]:
            if isinstance(it, dict):
                print("   ", it.get("created_at") or it.get("createdAt") or it.get("submit_time"),
                      it.get("_id"), it.get("status"), (it.get("result") or [{}])[0].get("precision_ratio") if it.get("result") else "")
