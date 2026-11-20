import io
L = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("== kernel 1..96 ==")
for i in range(0, 96):
    if i < len(L): print("%4d %s" % (i + 1, L[i].rstrip()))
