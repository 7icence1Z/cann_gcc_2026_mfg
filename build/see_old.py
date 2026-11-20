import io, os, re
def probe(tag, d):
    P = os.path.join("ops/radius", d, "op_kernel", "radius.cpp")
    if not os.path.exists(P):
        print("== %s (%s) 不存在" % (tag, d)); return
    L = io.open(P, encoding="utf-8").read().splitlines()
    print("== %s  (%s)  %d 行 ==" % (tag, d, len(L)))
    for i, l in enumerate(L, 1):
        t = l.strip()
        if re.search(r"args_\.seg|xe\s*=|xb\s*=|yb\s*=|ignSame", t) and not t.startswith("//"):
            print("%4d %s" % (i, t[:150]))
for tag, d in [("v169-full","v169-fullwin"), ("v114","v114-suffixskip"), ("v151","v151-closedby")]:
    probe(tag, d)
print("--- 目录里以 v16x/v17x 开头的包 ---")
for n in sorted(os.listdir("ops/radius")):
    if n.startswith(("v168","v169","v114","v151")): print("   ", n)
