import io
P = "ops/radius/v115-suffixlocal/op_host/radius.cpp"
L = io.open(P, encoding="utf-8").read().splitlines()
print("== op_host/radius.cpp %d 行 ==" % len(L))
for i, l in enumerate(L, 1):
    print("%4d %s" % (i, l.rstrip()))
