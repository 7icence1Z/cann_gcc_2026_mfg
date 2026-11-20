import io, os
p = "tools/radius_hostsim.py"
t = io.open(p, encoding="utf-8").read()
helper = "static inline int64_t capK_sel(int64_t K, bool capf) {\n    if (!capf) return K;\n    int64_t v = (K * 456 + 500) / 1000;\n    if (v < 1) v = 1;\n    if (v > K) v = K;\n    return v;\n}\n"
assert t.count(helper) == 1
t = t.replace(helper, "", 1)
anchor = "static const int G_SEG = __G_SEG__;"
assert t.count(anchor) == 1
t = t.replace(anchor, helper + anchor, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("moved, size", os.path.getsize(p))
