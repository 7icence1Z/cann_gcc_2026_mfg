import difflib, pathlib
A = pathlib.Path(r"ops/radius/v2058-t8-halo2d-ycast/op_kernel/radius.cpp")
B = pathlib.Path(r"ops/radius/v2059-us4-directcs/op_kernel/radius.cpp")
a = A.read_text(encoding="utf-8").splitlines()
b = B.read_text(encoding="utf-8").splitlines()
d = list(difflib.unified_diff(a, b, "v2058", "v2059", n=4, lineterm=""))
out = pathlib.Path(r"build/_d2059.txt")
out.write_text("\n".join(d), encoding="utf-8", newline="\n")
print(len(a), len(b), len(d))
