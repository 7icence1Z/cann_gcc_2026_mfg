import io
L = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("== kernel 251..324 ==")
for i in range(250, len(L)):
    print("%4d %s" % (i + 1, L[i].rstrip()))
