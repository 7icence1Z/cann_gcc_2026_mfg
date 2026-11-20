import io
L = io.open("ops/radius/v110-vec/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("=== v110 RadiusVecRun 的门控/收点骨架 ===")
for n in range(118, 172):
    print(f"{n}: {L[n-1][:160]}")
