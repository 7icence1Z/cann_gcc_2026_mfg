import io
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
print("=== L4920-5012 ===")
for i in range(4920, 5013):
    print("%4d | %s" % (i, L[i-1].rstrip()[:186]))
