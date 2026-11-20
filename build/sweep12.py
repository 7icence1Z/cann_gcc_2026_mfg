import io
L = io.open("ops/radius/v112-prefilter/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
start = next(n for n, l in enumerate(L, 1) if "inline void RadiusRunRange" in l)
print("RadiusRunRange at L", start)
for n in range(start, start + 26):
    if n <= len(L): print(f"{n}: {L[n-1][:150]}")
