import io
L = io.open("tools/pre_submit.py", encoding="utf-8").read().splitlines()
for i, l in enumerate(L, 1):
    if "S4" in l or "hostsim" in l and ("all" in l or "policy" in l or "RADIUS" in l):
        print("%4d %s" % (i, l))
