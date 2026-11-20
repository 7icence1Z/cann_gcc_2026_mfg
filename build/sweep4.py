import io
L = io.open("ops/radius/v111-xbatch-skip/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("=== 取点/距离助手 ====")
for n in range(60, 126):
    print(f"{n}: {L[n-1]}")
