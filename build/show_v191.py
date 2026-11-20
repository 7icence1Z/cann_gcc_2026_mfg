import io, difflib
a = io.open("ops/radius/v169-fullscan/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
b = io.open("ops/radius/v191-localj/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for ln in difflib.unified_diff(a, b, "v169", "v191", n=1, lineterm=""):
    print(ln)
