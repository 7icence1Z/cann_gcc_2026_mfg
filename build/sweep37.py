import io, difflib
a = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
b = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
d = [x for x in difflib.unified_diff(a, b, "v84", "v115", lineterm="", n=0)]
print("\n".join(d))
print("hunks:", sum(1 for x in d if x.startswith("@@")))
