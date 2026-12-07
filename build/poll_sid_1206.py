import sys
import time
sys.path.insert(0, "tools")
import cannjudge as cj

sid = sys.argv[1]
max_wait = int(sys.argv[2]) if len(sys.argv) > 2 else 120
t0 = time.time()
while True:
    r = cj.request("GET", f"/api/submissions/{sid}")
    st = r.get("status")
    if st not in (None, "Pending", "Judging", "Running", "Compiling", "Queueing"):
        print(f"FINAL sid={sid} status={st} score={r.get('score')}")
        for idx, x in enumerate(r.get("result", [])[:8]):
            print(f"  c{idx+1}: {x.get('testcase_status'):14s} time={str(x.get('time')):>12s} prec={x.get('precision_ratio')}")
            if x.get("testcase_status") not in ("Pass", "Skipped") and x.get("msg"):
                print("    msg:", str(x.get("msg"))[:300])
        break
    if time.time() - t0 > max_wait:
        print(f"STILL {st} after {int(time.time()-t0)}s")
        break
    time.sleep(5)
