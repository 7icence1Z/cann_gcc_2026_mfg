import io, re
P = r"build\v2202_suite\_out\_tu_nhx_v2335-us4-fma.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
print("=== 向量原语定义处 ===")
for i, s in enumerate(L, 1):
    if re.match(r"\s*(inline\s+)?(void|LocalTensor|template)", s) or "Sort32" in s or "MrgSort" in s:
        pass
# 直接找 Sort32 / MrgSort / Gather 的函数体
for name in ("Sort32", "MrgSort", "Gather"):
    print("--- %s ---" % name)
    for i, s in enumerate(L, 1):
        if re.search(r"\b%s\s*\(" % name, s) and ("void" in s or "template" in s or "inline" in s):
            for k in range(i, min(i+16, len(L)+1)):
                t = L[k-1]
                if "GetValue" in t or "SetValue" in t or "g_n_" in t:
                    print("  %5d*| %s" % (k, t.rstrip()[:170]))
                elif k <= i+3:
                    print("  %5d | %s" % (k, t.rstrip()[:170]))
            print()
