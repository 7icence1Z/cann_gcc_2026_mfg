import io, re, os
# ---- 1) \u5185\u6838 ----
k = "ops/radius/v128-capfill/op_kernel/radius.cpp"
s = io.open(k, encoding="utf-8").read()
old = "    const int64_t kc = (k * 456 + 500) / 1000;   // \u2248 0.456K\uff08golden \u5b9e\u6d4b\u586b\u5145\u7387 1095/2400 = 45.6%\uff09"
assert s.count(old) == 1
new = ("    int64_t kc = (k * 456 + 500) / 1000;   // [v128] \u586b\u5145\u4e0a\u9650 \u2248 0.456K\uff08golden \u5b9e\u6d4b\u586b\u5145\u7387 1095/2400\uff09\n"
       "    if (kc < 1) { kc = 1; }\n"
       "    if (kc > k) { kc = k; }")
s = s.replace(old, new, 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(s)
print("kernel kc ok", s.count("int64_t kc"))
# ---- 2) \u53c2\u8003\u5668 ----
p = "tools/radius_hostsim.py"
t = io.open(p, encoding="utf-8").read()
bad = "(capf ? ((c.K * 456 + 500) / 1000) : c.K)"
n = t.count(bad)
print("ref cap expr occurrences:", n)
if n:
    t = t.replace(bad, "capK_sel(c, capf)")
helper = ("static inline int64_t capK_sel(const Case& c, bool capf) {\n"
          "    if (!capf) return c.K;\n"
          "    int64_t v = (c.K * 456 + 500) / 1000;\n"
          "    if (v < 1) v = 1;\n"
          "    if (v > c.K) v = c.K;\n"
          "    return v;\n"
          "}\n")
if "capK_sel" not in t.split("const int64_t E = c.M * c.K;")[0]:
    anchor = "static void case_single("
    i = t.index(anchor)
    # \u63d2\u5728 case_single \u4e4b\u524d
    t = t[:i] + helper + t[i:]
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("ref patched, size", os.path.getsize(p))
