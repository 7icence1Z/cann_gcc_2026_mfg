import json
import sys
sys.path.insert(0, "tools")
import cannjudge as cj

r = cj.request("GET", "/api/problems/6af1ca066bd0f9be379a6c84")
data = r.get("data", r)
print("ranking_testcase_count:", data.get("ranking_testcase_count"))
print("total_testcase_count:", data.get("total_testcase_count"))
print("soc_version:", data.get("soc_version"))
print("ddk_version:", data.get("ddk_version"))
print("score_mode:", data.get("score_mode"))
print("testcases:", json.dumps(data.get("testcases"), ensure_ascii=False)[:1000])
print("\n=== DESC ===\n")
print(data.get("desc", ""))
