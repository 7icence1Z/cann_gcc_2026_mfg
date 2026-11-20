import io
L = io.open("ops/radius/v110-vec/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("=== L296-360（逐查询：算 d2 → ReduceMax → 收点）===")
for n in range(296, 361):
    if n <= len(L): print(f"{n}: {L[n-1][:168]}")
