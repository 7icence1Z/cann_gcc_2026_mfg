import json, sys
sys.path.insert(0, "tools")
import cannjudge as J
r = J.request("GET", "/api/submissions/6b03b5f785ad43bbe08cdb93")
res = r.get("result") or []
print("n_result =", len(res))
for i, c in enumerate(res):
    print("--- case", i, "keys:", list(c.keys()))
    for k, v in c.items():
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        if k in ("msg", "stderr", "stdout", "error"):
            print("   ", k, "=", s[:800].replace("\n", " | "))
        elif k in ("status", "time", "precision", "time_us", "id"):
            print("   ", k, "=", s)
print("judge_revision =", r.get("judge_revision"), "status =", r.get("status"))
print("files =", json.dumps(r.get("files"), ensure_ascii=False)[:300])