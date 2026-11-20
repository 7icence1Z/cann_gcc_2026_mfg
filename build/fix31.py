import io
p = "tools/radius_hostsim.py"
L = io.open(p, encoding="utf-8").read().split("\n")
# 撤掉误插（policy 7 专用路径）
L = [l for l in L if "const int64_t sb = slotbl" not in l or l.strip().startswith("const int64_t sb") is False]
s = "\n".join(L)
# 复位 policy 7 的两行
s = s.replace("out[sb * c.K + cnt] = i;\n                            out[E + sb * c.K + cnt] = j;",
              "out[i * c.K + cnt] = i;\n                            out[E + i * c.K + cnt] = j;", 1)
# 在主 ref_run 的 cnt 之后插入（该行缩进 12 空格）
old = "            int64_t cnt = 0;\n            if (c.r > 0.0f) {                        // \u9898\u9762: r = 0 \u65f6\u65e0\u547d\u4e2d"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "            int64_t cnt = 0;\n            const int64_t sb = slotbl ? (i - yb) : i;   // [v152] \u6279\u5185\u69fd\u4f4d\u57fa\u5740\n            if (c.r > 0.0f) {                        // \u9898\u9762: r = 0 \u65f6\u65e0\u547d\u4e2d", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("fixed")
