import io
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for i in range(3493, 3560):
    print("%5d %s" % (i, L[i-1].rstrip()))
print("=== 5765-5800 Process gate ===")
for i in range(5765, 5800):
    print("%5d %s" % (i, L[i-1].rstrip()))
