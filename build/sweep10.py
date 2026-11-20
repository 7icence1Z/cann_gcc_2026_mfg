import io
L = io.open("ops/radius/v110-vec/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
# 找 RadiusVecRun 的定义区间与其中的"逐查询块门控"循环
start = None
for n, l in enumerate(L, 1):
    if "inline void RadiusVecRun" in l:
        start = n
print("RadiusVecRun 定义在 L", start)
for n in range(start or 1, (start or 1) + 95):
    if n <= len(L):
        s = L[n-1]
        if any(k in s for k in ("for (", "if (", "Reduce", "Gather", "GetValue", "Duplicate", "SetValue", "return")):
            print(f"{n}: {s[:165]}")
