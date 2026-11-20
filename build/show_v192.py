import io, difflib
a = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
b = io.open("ops/radius/v192-equalbatch/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for ln in difflib.unified_diff(a, b, "v115", "v192", n=1, lineterm=""):
    print(ln)
