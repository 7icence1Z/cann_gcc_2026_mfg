import io
L = io.open("ops/radius/v112-prefilter/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if "RadiusFillRange(" in l and "inline" not in l:
        print(f"{n}: {l[:150]}")
print("--- 上下文 ---")
start = next(n for n, l in enumerate(L, 1) if "inline void RadiusRunRange" in l)
for n in range(start + 26, start + 52):
    if n <= len(L): print(f"{n}: {L[n-1][:150]}")
