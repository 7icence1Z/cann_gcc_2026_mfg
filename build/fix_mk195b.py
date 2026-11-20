import io
# 1) mk 脚本：全量窗时 yb 传 0，使剔除退化成全局 j==i（= radius_cpu 的 neighbors != i）
p = "build/mk_v195.py"
s = io.open(p, encoding="utf-8").read()
o = "RadiusScanQueryNear<DD, FP16>(i, 0, a.n, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
n = "RadiusScanQueryNear<DD, FP16>(i, 0, a.n, 0, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
assert s.count(o) == 1, s.count(o)
s = s.replace(o, n)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mk_v195.py: yb 已改传 0（全局剔除 + 全量窗）")
