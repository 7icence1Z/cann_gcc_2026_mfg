import io
L = io.open("ops/radius/v117b-vec-suffix/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if ("o1[" in l) or ("out1" in l) or ("Out1" in l) or ("= j" in l and "//" not in l):
        print(f"{n}: {l[:150]}")
print("---- total lines:", len(L))
