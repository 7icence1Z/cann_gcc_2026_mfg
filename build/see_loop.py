import io
L = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for i in range(190, 220):
    print("%4d %s" % (i + 1, L[i].rstrip()))
