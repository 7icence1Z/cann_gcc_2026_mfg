import io, os
p = "tools/radius_hostsim.py"
t = io.open(p, encoding="utf-8").read()
old = "static inline int64_t capK_sel(const Case& c, bool capf) {\n    if (!capf) return c.K;\n    int64_t v = (c.K * 456 + 500) / 1000;\n    if (v < 1) v = 1;\n    if (v > c.K) v = c.K;\n    return v;\n}"
assert t.count(old) == 1, t.count(old)
new = "static inline int64_t capK_sel(int64_t K, bool capf) {\n    if (!capf) return K;\n    int64_t v = (K * 456 + 500) / 1000;\n    if (v < 1) v = 1;\n    if (v > K) v = K;\n    return v;\n}"
t = t.replace(old, new, 1)
n = t.count("capK_sel(c, capf)")
t = t.replace("capK_sel(c, capf)", "capK_sel(c.K, capf)")
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("fixed calls:", n, "size:", os.path.getsize(p))
