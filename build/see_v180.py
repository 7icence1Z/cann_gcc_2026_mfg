import io, re
P = "ops/radius/v180-allempty/op_kernel/radius.cpp"
L = io.open(P, encoding="utf-8").read().splitlines()
print("--- kernel 170..205 ---")
for i in range(169, 206):
    if i < len(L): print("%4d %s" % (i + 1, L[i].rstrip()))
print("--- 含 r2 的行 ---")
for i, l in enumerate(L, 1):
    if "r2" in l: print("%4d %s" % (i, l.rstrip()))
