import io
P = r"ops\radius\v2335-us4-fma\op_host\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
print("host lines:", len(L))
for i in range(58, 135):
    print("%4d %s" % (i, L[i-1]))
