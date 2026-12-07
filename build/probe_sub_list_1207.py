import sys, json
sys.path.insert(0, "tools")
import cannjudge as cj

PID = "6af1ca066bd0f9be379a6c84"
UID = "6ad62e95193e507d8e3d7dd7"

cands = [
    f"/api/submissions?problem_id={PID}&user_id={UID}&page=1&size=20",
    f"/api/submissions?problemId={PID}&userId={UID}&page=1&size=20",
    f"/api/users/{UID}/submissions?page=1&size=20",
    f"/api/submissions/mine?problem_id={PID}&page=1&size=20",
    f"/api/problems/{PID}/submissions?user_id={UID}&page=1&size=20",
]
for p in cands:
    try:
        r = cj.request("GET", p)
        s = json.dumps(r, ensure_ascii=False)
        print("OK", p, "len", len(s))
        print(s[:600])
    except SystemExit as e:
        print("ERR", p, str(e)[:200])
    print("-" * 80)
