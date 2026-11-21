import io
p = r"build\research\f2\_dbg_radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
# 把打印块从 barrier 后面挪到 wo0/wo1/wo2 声明之后
blk_start = s.index("            if (q < 3) {\n                fprintf(stderr, \"DBG-q")
blk_end = s.index("            }\n", s.index("mkw.GetValue(wo0 + 2u)", blk_start)) + len("            }\n")
blk = s[blk_start:blk_end]
s = s[:blk_start] + s[blk_end:]
anchor = "            int64_t wb0 = 0, bt0 = 0, wb1 = 0, bt1 = 0, wb2 = 0, bt2 = 0;"
assert s.count(anchor) == 1
s = s.replace(anchor, blk + anchor, 1)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("moved")
