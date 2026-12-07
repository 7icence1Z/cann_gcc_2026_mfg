import sys, time
sys.path.insert(0, "tools")
import cannjudge as cj

SID = "6b1597b185ad43bbe0650608"
deadline = time.time() + 420.0
last = None
while True:
    try:
        r = cj.request("GET", "/api/submissions/" + SID)
    except SystemExit as e:
        print("poll error:", str(e)[:120])
        r = None
    if r is not None:
        st = r.get("status")
        if st != last:
            print("%s status=%s score=%s create_time=%s" % (time.strftime("%H:%M:%S"), st,
                  r.get("score"), r.get("create_time")), flush=True)
            last = st
        if st not in ("Pending", "Running", None):
            print("FINAL status=%s score=%s create_time=%s" % (st, r.get("score"), r.get("create_time")))
            sys.exit(0)
    if time.time() > deadline:
        print("TIMEOUT still status=%s" % last)
        sys.exit(2)
    time.sleep(15)
