import io
p = "tools/radius_hostsim.py"
L = io.open(p, encoding="utf-8").read().split("\n")
# 1) bool 声明
i = next(n for n, l in enumerate(L) if l.strip() == "bool rmlocal = false;")
L.insert(i + 1, "    bool slotbl = false;      // [v152] \u69fd\u4f4d\u57fa\u5740\u6539\u6210\u6279\u5185\u5e8f\u53f7 (i - py[b]) * K")
# 2) policy 31
i = next(n for n, l in enumerate(L) if "case 29:" in l)
L.insert(i, "    case 31: win = 1; rm = c.ign; openr = true; rmlocal = true; slotbl = true; break;   // [v152] v115 + \u6279\u5185\u69fd\u4f4d\u57fa\u5740")
# 3) sb 插入 (在 int64_t cnt = 0; 之后)
i = next(n for n, l in enumerate(L) if l.strip() == "int64_t cnt = 0;")
L.insert(i + 1, "            const int64_t sb = slotbl ? (i - yb) : i;   // [v152]")
# 4) 只改 writer 的四行
for n, l in enumerate(L):
    if ("out[i * c.K + cnt]" in l) or ("out[E + i * c.K + cnt]" in l) or ("out[i * c.K + t]" in l and n > 280) or ("out[E + i * c.K + t]" in l and n > 280):
        L[n] = l.replace("i * c.K", "sb * c.K")
s = "\n".join(L)
s = s.replace("'closedby': 30", "'closedby': 30, 'slotbl': 31", 1)
s = s.replace("G_POLICY == 29 || G_POLICY == 30", "G_POLICY == 29 || G_POLICY == 30 || G_POLICY == 31", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim patched")
