import io, re
L = io.open("ops/radius/v117b-vec-suffix/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if re.search(r"RadiusDist2|RadiusVecRun<|const int64_t kk|Adds\(tt, tt, a\.r2", l):
        print(f"{n}: {l.strip()[:130]}")
print("--- RadiusDist2 body ---")
for n in range(96, 116):
    print(f"{n}: {L[n-1][:120]}")
