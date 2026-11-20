import io, difflib
a = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
b = io.open("ops/radius/v122-top8probe/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
d = list(difflib.unified_diff(a, b, "v84", "v122", lineterm="", n=1))
print("\n".join(d))
print("---- hunks:", sum(1 for x in d if x.startswith("@@")))
