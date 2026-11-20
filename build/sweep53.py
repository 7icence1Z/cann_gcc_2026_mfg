import io, re
L = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(36, 62):
    print(f"{n}: {L[n-1][:120]}")
print("---- cnt == k \u51fa\u73b0\u5904")
for n, l in enumerate(L, 1):
    if "cnt == k" in l or "cnt ==" in l:
        print(f"{n}: {l.strip()[:110]}")
