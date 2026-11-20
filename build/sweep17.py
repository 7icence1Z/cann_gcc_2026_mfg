import io, os
from pathlib import Path
ds = sorted([p.name for p in Path("ops/radius").iterdir() if p.is_dir() and p.name.startswith("v8")])
print("v8x 目录:", ds)
L = io.open("ops/radius/v111-xbatch-skip/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("=== v111 窗口计算处 ===")
for n, l in enumerate(L, 1):
    if any(t in l for t in ("a.seg", "a.px[", "xb =", "xe =", "bp")):
        print(f"{n}: {l[:150]}")
