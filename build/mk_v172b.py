import io
P = "ops/radius/v172-closedlocalbx/op_kernel/radius.cpp"
s = io.open(P, encoding="utf-8").read()
old = "args_.seg = (td.ignoreSame != 0u);"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "args_.seg = (td.bx > 1u);")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("已改:", [l.strip() for l in s.splitlines() if "args_.seg" in l])
