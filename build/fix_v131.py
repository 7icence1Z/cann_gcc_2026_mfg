import io
k = "ops/radius/v131-vecexact/op_kernel/radius.cpp"
s = io.open(k, encoding="utf-8").read()
assert s.count("a.r2 * 1.00001f + 1e-30f") == 1
s = s.replace("a.r2 * 1.00001f + 1e-30f", "a.r2 * 1.01f + 1e-30f")
io.open(k, "w", encoding="utf-8", newline="\n").write(s)
n = "ops/radius/v131-vecexact/NOTES.md"
t = io.open(n, encoding="utf-8").read()
t = t.replace("`r2s = r2 * 1.00001f + 1e-30f`", "`r2s = r2 * 1.01f + 1e-30f`")
t = t.replace("\u628a `1.00001f` \u653e\u5927\u5230 `1.01f`", "\u628a `1.01f` \u518d\u653e\u5927\u5230 `1.2f`")
io.open(n, "w", encoding="utf-8", newline="\n").write(t)
print("ok", s.count("1.01f"))
