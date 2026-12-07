import io
P = r"ops\radius\v2335-us4-fma\op_host\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for a, b in [(50, 70), (110, 120), (214, 252)]:
    print("=== host L%d-%d ===" % (a, b))
    for i in range(a, b + 1):
        print("%4d | %s" % (i, L[i-1].rstrip()[:175]))
