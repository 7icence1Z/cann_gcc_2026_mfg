import io, re, os
L = io.open("ops/radius/LEDGER.md", encoding="utf-8").read().splitlines()
keys = ["v43", "pxbatch", "searchsorted", "bx != by", "bx!=by", "Bx != By", "8 位", "8位", "八位"]
for i, l in enumerate(L, 1):
    if any(k in l for k in keys):
        print("%4d| %s" % (i, l.strip()[:230]))
print("="*60, "dirs")
for d in sorted(os.listdir("ops/radius")):
    if d.startswith(("v4","v3","v5")) and os.path.isdir("ops/radius/"+d):
        print("  ", d)
