"""Rewrite data_mb1/meta.txt from bx=by=2 to bx=by=1 (single batch)."""
import os
import sys

d = sys.argv[1]
p = os.path.join(d, "meta.txt")
lines = open(p).read().splitlines()
meta = {}
for line in lines:
    q = line.split()
    if q:
        meta[q[0]] = q[1:]
n = int(meta["n"][0])
m = int(meta["m"][0])
out = []
for line in lines:
    if line.startswith("px "):
        out.append("px 0 %d" % n)
    elif line.startswith("py "):
        out.append("py 0 %d" % m)
    else:
        out.append(line)
open(p, "w").write("\n".join(out) + "\n")
print("meta -> bx=1 by=1 n=%d m=%d" % (n, m))
print("\n".join(out))
