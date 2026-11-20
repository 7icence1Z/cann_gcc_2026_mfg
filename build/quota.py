import sys, json
sys.path.insert(0, "tools")
import cannjudge as cj
pid = cj.problem_id("radius")
r = cj.request("GET", f"/api/submissions/problem/{pid}/latest")
def walk(o, pre=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, (dict, list)):
                walk(v, pre + "/" + str(k))
            else:
                s = str(v)
                if len(s) > 90: s = s[:90] + "..."
                print("%-52s %s" % (pre + "/" + str(k), s))
    elif isinstance(o, list):
        for i, v in enumerate(o[:3]):
            walk(v, pre + "[%d]" % i)
walk(r)
