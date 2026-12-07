import sys, json
sys.path.insert(0, "tools")
import cannjudge as cj

pid = "6af1ca066bd0f9be379a6c84"
OUR_UID = "6ad62e95193e507d8e3d7dd7"
OUR_SID = "6b158ca285ad43bbe03ad89f"

r = cj.request("GET", f"/api/problems/{pid}/ranking")
print("total=%s pages=%s size=%s cur=%s total_testcase_count=%s" % (
    r.get("total"), r.get("pages"), r.get("size"), r.get("current"), r.get("total_testcase_count")))
rows = r["rows"]
print("-" * 118)
for x in rows[:10]:
    t = x.get("team") or {}
    times = [c.get("time") for c in (x.get("result") or [])]
    print("%3d | %-18s | team=%-14s | score=%s | sid=%s | %s" % (
        x["rank"], (x.get("user") or {}).get("nickname"), t.get("team_name"), x.get("score"),
        x.get("submission_id"), x.get("status")))
    print("      times=", times)
print("-" * 118)
ours = [x for x in rows if x.get("user_id") == OUR_UID]
print("OUR rows in page1:", json.dumps(ours, ensure_ascii=False)[:1500])
pages = int(r.get("pages") or 1)
found = False
for p in range(2, min(pages, 40) + 1):
    rr = cj.request("GET", f"/api/problems/{pid}/ranking?page={p}&size={r.get('size')}")
    for x in rr.get("rows") or []:
        if x.get("user_id") == OUR_UID:
            found = True
            print("OUR ROW page", p, ":", json.dumps(x, ensure_ascii=False)[:2000])
    if found:
        break
if not found and not ours:
    print("OUR uid not found in pages 2..%d" % min(pages, 40))
print("=" * 118)
print("TOTAL PAGES", pages)
