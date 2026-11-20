import io
L = io.open("ops/radius/v195-nearestk/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for i, ln in enumerate(L, 1):
    if "RadiusScanQueryNear<" in ln or "] by > 1" in ln or "if (a.by > 1" in ln:
        for k in range(max(0, i-3), min(len(L), i+4)):
            print("%4d|%s" % (k+1, L[k]))
        print("-"*40)
