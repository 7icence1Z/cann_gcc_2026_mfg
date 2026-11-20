import io, os, glob
for d in sorted(glob.glob("ops/radius/v1*")):
    k = os.path.join(d, "op_kernel", "radius.cpp")
    if not os.path.exists(k): continue
    s = io.open(k, encoding="utf-8").read()
    L = s.splitlines()
    win = "?"
    for l in L:
        t = l.strip()
        if t.startswith("xe = a.") or t.startswith("xe = "):
            win = t[:46]
    r1 = "?"
    for l in L:
        if "o1[" in l and "=" in l:
            r1 = l.strip()[:60]
    print("%-22s | %-40s | %s" % (os.path.basename(d), win, r1))
