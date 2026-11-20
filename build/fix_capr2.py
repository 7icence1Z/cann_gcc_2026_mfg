import io, os
p = "tools/radius_hostsim.py"
t = io.open(p, encoding="utf-8").read()
old = "static const int64_t G_CAPR = __G_CAPR__;   // [v128+] \u586b\u5145\u7387\u5206\u5b50/1000\n"
assert t.count(old) == 1
t = t.replace(old, "", 1)
anchor = "static inline int64_t capK_sel("
assert t.count(anchor) == 1
t = t.replace(anchor, old + anchor, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("ok", os.path.getsize(p))
