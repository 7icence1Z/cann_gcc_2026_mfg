import io, re
# 1) 探针定义
for P in [r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"]:
    L = io.open(P, encoding="utf-8", newline="").read().split("\n")
    for i, s in enumerate(L, 1):
        if "RadiusProbeHook" in s and ("inline" in s or "define" in s or "PROBE_STAT" in s or "g_" in s):
            for k in range(max(1, i-6), min(i+14, len(L)+1)):
                print("%4d | %s" % (k, L[k-1].rstrip()[:172]))
            print("...")
