import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
print("=== 参考实现的窗口/剔除上下文 L178-222 ===")
for n in range(178, 223):
    if n <= len(L): print(f"{n}: {L[n-1][:150]}")
