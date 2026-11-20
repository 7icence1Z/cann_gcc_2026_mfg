import io, os, re
vs = ["v22","v23","v125-closedglobal","v134-closedlocal","v151-closedby","v115-suffixlocal","v84","v88","v96"]
dirs = sorted(os.listdir("ops/radius"))
def find(prefix):
    for d in dirs:
        if d == prefix or d.startswith(prefix + "-"):
            return d
    return None
for v in vs:
    d = find(v)
    if not d:
        print("!! missing", v); continue
    p = "ops/radius/%s/op_kernel/radius.cpp" % d
    if not os.path.isfile(p):
        print("!! no kernel", d); continue
    t = io.open(p, encoding="utf-8").read().splitlines()
    print("="*12, d)
    for i, l in enumerate(t, 1):
        if "seg" in l and ("=" in l) and ("td" in l or "args_" in l):
            print("  %4d| %s" % (i, l.strip()[:150]))
