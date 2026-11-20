import io, difflib
a = io.open("ops/radius/v156-emptyprobe/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
b = io.open("ops/radius/v163-structread/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
d = list(difflib.unified_diff(a, b, "v156", "v163", lineterm="", n=2))
print("diff 行数 =", len(d))
for ln in d:
    print(ln)
