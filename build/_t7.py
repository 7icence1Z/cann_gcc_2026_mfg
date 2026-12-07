import io
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for a, b in [(3493, 3540), (1768, 1812)]:
    print("=== L%d-%d ===" % (a, b))
    for i in range(a, b + 1):
        print("%5d | %s" % (i, L[i-1].rstrip()[:180]))
