import io
L = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("=== v84-suffixwin 的窗口/剔除 ===")
for n, l in enumerate(L, 1):
    if any(t in l for t in ("a.seg", "a.px[", "xb =", "xe =", "ignSame", "== i", "yb =", "a.py[")):
        print(f"{n}: {l[:155]}")
