import io, os, shutil
src, dst = "ops/radius/v115-suffixlocal", "ops/radius/v169-fullscan"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8").read()
old = "    args_.seg = (td.bx > 1u);"
assert s.count(old) == 1
new = """    // [v169] 强制关掉分批窗口：全局扫描 [0,n) + 空剔除基准 yb=0
    //   于是剔除判据退化成 (j - 0) == (i - 0) 即 j == i —— 正好是全局自剔除，
    //   就是 k 注释里那个 naive numpy 模型：
    //       d2 = ((x - y[i])**2).sum(-1); idx = np.nonzero(d2 <= r*r)[0]
    //       if ign: idx = idx[idx != i];  take idx[:k]
    //   这一格一直没被干净跑过（旧读数都是在 seg 门控下测的）。
    args_.seg = false;"""
s = s.replace(old, new)
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes =", len(s.encode("utf-8")))
for ln, line in enumerate(s.splitlines(), 1):
    if 273 <= ln <= 285:
        print("  %4d| %s" % (ln, line))
