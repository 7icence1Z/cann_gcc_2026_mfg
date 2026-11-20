import io
L = io.open("ops/radius/v195-nearestk/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for i in range(240, 258):
    if i < len(L): print("%4d|%s" % (i+1, L[i]))
