import io, re
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for a, b in [(2050, 2070), (2071, 2100)]:
    print("=== L%d-%d ===" % (a, b))
    for i in range(a, b + 1):
        print("%5d | %s" % (i, L[i-1].rstrip()[:178]))
print("\n=== all SetGlobalBuffer / DataCopyPad in 2000-2180 ===")
for i in range(2000, 2181):
    l = L[i-1]
    if re.search(r"SetGlobalBuffer|DataCopyPad|SetValue|o0\[|o1\[", l):
        print("%5d | %s" % (i, l.rstrip()[:178]))
