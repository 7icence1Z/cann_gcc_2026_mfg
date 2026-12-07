import sys, json
sys.path.insert(0, "tools")
import cannjudge as cj

sids = {
    "v2616-ign-local": "6b152e4685ad43bbe0e0a5b3",
}
for name, sid in sids.items():
    try:
        r = cj.request("GET", "/api/submissions/" + sid)
    except SystemExit as e:
        print(name, "ERR", e)
        continue
    print("=" * 100)
    print(name, sid, "status=", r.get("status"), "score=", r.get("score"))
    for i, x in enumerate((r.get("result") or [])[:8]):
        print("  c%d %-14s time=%s prec=%s best=%s" % (
            i + 1, x.get("testcase_status"), x.get("time"), x.get("precision_ratio"), x.get("best_time")))
