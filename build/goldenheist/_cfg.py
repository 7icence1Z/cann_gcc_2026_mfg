import io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
c = json.load(open("build/api/p_api_contests_6aed4926a5348dcef5dd8d0c.json", encoding="utf-8"))
keys = ["visible_testcase_count", "ranking_testcase_count", "score_mode", "iterations", "use_baseline",
        "submit_enabled", "submit_repo_url", "organization_mode", "zone_id", "seal_time", "start_time", "end_time"]
for k in keys:
    print(f"{k:24s} = {json.dumps(c.get(k), ensure_ascii=False)}")
p = json.load(open("build/api/p_api_problems_6af1ca066bd0f9be379a6c84.json", encoding="utf-8"))
for k in ["total_testcase_count", "ranking_testcase_count", "score_mode", "iterations", "use_baseline",
          "judge_revision", "judge_baseline_verified", "cann_version", "code_template", "difficulty",
          "version_no", "enable_cannlab", "ranking_submission_mode"]:
    print(f"{k:24s} = {json.dumps(p.get(k), ensure_ascii=False)}")
print("testcase ids:", [t["testcase_id"] for t in p["testcases"]])
