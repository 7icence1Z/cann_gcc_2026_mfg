import io
kp = "ops/radius/v169-fullscan/op_kernel/radius.cpp"
s = io.open(kp, encoding="utf-8").read()
for a, b in [
    ("    // [v169] 强制关掉分批窗口：全局扫描 [0,n) + 空剔除基准 yb=0\n    //   于是剔除判据退化成 (j - 0) == (i - 0) 即 j == i —— 正好是全局自剔除，\n    //   就是 k 注释里那个 naive numpy 模型：\n    //       d2 = ((x - y[i])**2).sum(-1); idx = np.nonzero(d2 <= r*r)[0]\n    //       if ign: idx = idx[idx != i];  take idx[:k]\n    //   这一格一直没被干净跑过（旧读数都是在 seg 门控下测的）。\n    args_.seg = false;",
     "        // [v169] 强制关掉分批窗口：全局扫描 [0,n) + 剔除基准 yb=0\n        //   剔除判据退化成 (j - 0) == (i - 0) 即 j == i —— 正好是全局自剔除，\n        //   就是注释 L208 那个 naive numpy 模型：\n        //       d2 = ((x - y[i])**2).sum(-1); idx = np.nonzero(d2 <= r*r)[0]\n        //       if ign: idx = idx[idx != i];  take idx[:k]\n        //   这一格一直没被干净跑过（旧读数都在 seg 门控下）。\n        args_.seg = false;"),
]:
    assert s.count(a) == 1
    s = s.replace(a, b)
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes =", len(s.encode("utf-8")))
for ln, line in enumerate(s.splitlines(), 1):
    if 274 <= ln <= 290:
        print("  %4d| %s" % (ln, line))
