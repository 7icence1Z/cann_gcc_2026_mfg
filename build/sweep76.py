import io, difflib
a = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
b = io.open("ops/radius/v135-fillprobe10/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
d = list(difflib.unified_diff(a, b, "v115", "v135", lineterm="", n=2))
print("diff lines:", len(d))
print("\n".join(d[:80]))
