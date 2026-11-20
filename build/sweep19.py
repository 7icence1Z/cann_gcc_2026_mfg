import io
L = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("=== v84 SetTiling + 窗口块原文 ===")
for n in list(range(216, 232)) + list(range(266, 286)):
    if n <= len(L): print(f"{n}: {L[n-1][:150]}")
