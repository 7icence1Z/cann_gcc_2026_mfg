import io, difflib
a = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
b = io.open("ops/radius/v195-nearestk/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("v115 行数 %d -> v195 行数 %d" % (len(a), len(b)))
for ln in difflib.unified_diff(a, b, "v115", "v195", n=0, lineterm=""):
    print(ln)
