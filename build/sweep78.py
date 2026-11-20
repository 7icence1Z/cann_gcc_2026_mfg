import io
L = io.open("ops/radius/v142-bygatedfull/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n,l in enumerate(L,1):
    if "by > 1" in l or "-2" in l or "slot_p" in l:
        print(n, l.strip()[:100])
