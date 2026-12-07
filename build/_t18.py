import io, re
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
pats = ["RadiusSortCalib", "RadiusSortTabs", "spNmax", "spLeg96", "spPbase", "spCal"]
for i, s in enumerate(L, 1):
    for p in pats:
        if p in s:
            print("%4d | %s" % (i, s.rstrip()[:180]))
            break
