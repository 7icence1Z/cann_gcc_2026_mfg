import sys, pathlib
sys.path.insert(0, "tools")
import cannjudge as cj

sids = [
    ("v169-fullscan", "6afbd25a6bd0f9be37bea969"),
    ("v2602-mbgolden", "6b14f6a285ad43bbe0151474"),
    ("v2603-globalscan2p", "6b14f85e85ad43bbe01bac42"),
    ("v2630-mb-full", "6b1552a685ad43bbe06425bf"),
    ("v2643-p0-h2-badptr", "6b15e1d585ad43bbe05ef1f8"),
]
for name, sid in sids:
    r = cj.request("GET", "/api/submissions/" + sid)
    res = r.get("result") or []
    print(f"=== {name} ({sid}) status={r.get('status')} ===")
    if res:
        print("  keys:", list(res[0].keys()))
    for i, c in enumerate(res[:8], 1):
        print(f"  c{i}: status={c.get('status')} res={c.get('result')} prec={c.get('precision_ratio')} time={c.get('time')}")
