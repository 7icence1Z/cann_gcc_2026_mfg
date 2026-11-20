import io
L = io.open("ops/radius/v22/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if any(s in l for s in ["xb", "xe", "ignSame", "seg", "px[", "py["]):
        print(f"{n}: {l[:150]}")
