import io
L = io.open("ops/radius/v112-prefilter/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n in range(160, 205):
    print(f"{n}: {L[n-1]}")
