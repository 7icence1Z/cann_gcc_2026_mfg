import io
p = "ops/radius/v115-suffixlocal/op_kernel/radius.cpp"
L = io.open(p, encoding="utf-8").read().splitlines()
print("total", len(L))
for i in range(150, min(len(L), 300)):
    print("%4d| %s" % (i+1, L[i]))
