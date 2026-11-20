import io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = json.load(open("build/api/p_api_problems_contest_6aed4926a5348dcef5dd8d0c.json", encoding="utf-8"))
print(f"{'name':38s} {'total':>6} {'ranking':>8} {'len(tc)':>8} {'visible?':>8}")
for p in d:
    print(f"{p.get('name',''):38s} {p.get('total_testcase_count'):>6} {str(p.get('ranking_testcase_count')):>8} {len(p.get('testcases') or []):>8}")
