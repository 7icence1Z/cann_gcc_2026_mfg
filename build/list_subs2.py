import sys, json, ssl, urllib.request, urllib.error
sys.path.insert(0, "tools")
import cannjudge as cj
PID = "6af1ca066bd0f9be379a6c84"
BASE = "https://cannjudge.cn"
COOKIE = cj.cookie().strip()
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE
def get(path):
    req = urllib.request.Request(BASE + path, headers={
        "Cookie": COOKIE, "Referer": BASE + "/public/gcc_2026_mfg",
        "User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=25, context=CTX) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:160]
    except Exception as e:
        return -1, repr(e)[:160]
paths = [
    "/api/submissions?problemId=%s" % PID,
    "/api/submissions/mine?problemId=%s" % PID,
    "/api/problems/%s/last-submission" % PID,
    "/api/users/submissions?problemId=%s" % PID,
    "/api/submission/list?problemId=%s" % PID,
]
for p in paths:
    st, body = get(p)
    print("==", st, p)
    if st == 200:
        try:
            j = json.loads(body)
            print("   keys:", list(j)[:12] if isinstance(j, dict) else type(j))
            rows = j.get("rows") or j.get("data") or j.get("list") or []
            if isinstance(rows, dict): rows = rows.get("rows") or rows.get("list") or []
            print("   n=", len(rows) if isinstance(rows, list) else "?")
            for it in (rows[:10] if isinstance(rows, list) else []):
                print("   ", str(it.get("created_at") or it.get("createdAt") or it.get("submit_time"))[:24], it.get("_id"), it.get("status"))
        except Exception as e:
            print("   not json:", body[:120])
    else:
        print("   ", body[:120])
