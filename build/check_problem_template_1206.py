import json
import sys
sys.path.insert(0, "tools")
import cannjudge as cj

r = cj.api("GET", "/api/problems/6af1ca066bd0f9be379a6c84") if hasattr(cj, "api") else cj.request("GET", "/api/problems/6af1ca066bd0f9be379a6c84")
data = r.get("data", r)
print("KEYS:", list(data.keys()))
for k in ["name", "title", "cann_version", "ranking_submission_mode", "version_no", "judge_revision", "total_testcase_count"]:
    if k in data:
        print(f"  {k}: {data[k]}")
if "code_template" in data and data["code_template"]:
    ct = data["code_template"]
    print("code_template type:", type(ct), "len:", len(str(ct)))
    if isinstance(ct, dict):
        for fn, body in ct.items():
            print(f"\n=== TEMPLATE FILE: {fn} ===")
            print(body)
    else:
        print(str(ct)[:4000])
