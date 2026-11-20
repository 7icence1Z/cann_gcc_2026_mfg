import io, difflib
a = io.open("ops/radius/v125-closedglobal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
b = io.open("ops/radius/v134-closedlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
d = list(difflib.unified_diff(a, b, "v125", "v134", lineterm="", n=1))
print("\n".join(d[:60]))
print("... diff lines:", len(d))
