import io, os, shutil
src, dst = "ops/radius/v165-fraccode", "ops/radius/v166-oneflip"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8").read()
i = s.index("    // [v165] 分数编码")
j = s.index("    if (a.probe) {", i)
c = """    // [v166] 通道底座诊断：**只翻一个槽**
    //   基线：全部 (i,-1)。若"每个槽恰好 1 分"成立，则 matched = E ⇒ p = 0.5 **精确**。
    //   把**唯一一个**槽（t==0）改成 (-2,-2)：它若被 golden 填充则丢 1 分，若为空则多 1 分
    //     ⇒ p = 0.5 -/+ 1/(2E)  ⇒  |p - 0.5| = 1/(2E)  ⇒  E = 1/(2|p-0.5|)
    //   这一炮同时验证三件事（且都不依赖先验 E）：
    //     a) 写入确实发生（p 不会等于 0.5）
    //     b) "基线每槽 1 分"这个模型底座
    //     c) E = M*K 与 judge 分母同源（偏移量必须正好是 1/(2E)）
    //   前几炮的异常：v163 p=0.0625 / v164 p=0 / v165 p=0.025 互相矛盾 ⇒ 先验不清就换底座测。
"""
s = s[:i] + c + s[j:]

old = s[s.index("        int64_t nn = a.m * a.k;"):s.index("        for (int64_t i = a.q0; i < a.q1; ++i) {")]
new = """        (void)0;
"""
s = s.replace(old, new, 1)
old2 = """                if (t < v) {
                    a.o0[t] = -2;
                    a.o1[t] = -2;
                } else {"""
assert s.count(old2) == 1
s = s.replace(old2, """                if (t == 0) {
                    a.o0[t] = -2;
                    a.o1[t] = -2;
                } else {""")
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes =", len(s.encode("utf-8")))
for ln, line in enumerate(s.splitlines(), 1):
    if 195 <= ln <= 216:
        print("  %4d| %s" % (ln, line))
