import io
P = "ops/radius/v115-suffixlocal/op_kernel/radius.cpp"
L = io.open(P, encoding="utf-8").read().splitlines()
for i in range(96, 184):
    if i < len(L): print("%4d %s" % (i + 1, L[i].rstrip()))
