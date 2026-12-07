import sys
sys.path.insert(0, "tools")
import cannjudge as cj

sids = [
    ("v2639-xray", "6b1597b185ad43bbe0650608"),
    ("v2638-diag", "6b158ca285ad43bbe03ad89f"),
    ("v2625-contract", "6b15586385ad43bbe078449f"),
    ("v2627-singlefull", "6b15604885ad43bbe0958ffa"),
    ("v2630-mbfull", "6b1552a685ad43bbe06425bf"),
    ("v2643-h2badptr", "6b15e1d585ad43bbe05ef1f8"),
]
for name, sid in sids:
    r = cj.request("GET", "/api/submissions/" + sid)
    res = r.get("result") or []
    print(f"=== {name} ({sid}) status={r.get('status')} ===")
    for i, c in enumerate(res):
        if c.get("type") == "public":
            print(f"  c{i+1}: st={c.get('testcase_status')} prec={c.get('precision_ratio')} t={c.get('time')}")
