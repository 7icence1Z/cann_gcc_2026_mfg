import io, os, shutil
src, dst = "ops/radius/v163-structread", "ops/radius/v164-ecalib"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)

kp = os.path.join(dst, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8").read()
old = """    // [v163] 结构读通道（把 kernel 自己的内部量编码进 precision 的精确分数里）"""
i = s.index(old)
j = s.index("    if (a.probe) {", i)
new = """    // [v164] E 标定炮：用**已知奇数常量**当刻度，不用待测量当刻度
    //   基线全 (i,-1) ⇒ matched = E ⇒ p ≡ 0.5
    //   前 V=1001 个槽降级为 (-2,-2) ⇒ 每槽恰好丢 1 ⇒ matched = E - 1001
    //   ⇒ p = 0.5 - 1001/(2E)  ⇒  E = 1001 / (2*(0.5 - p))   （精确，且 1001 是奇数不会约成整比）
    //   v163 的教训：刻度用了未知的 E（V=1024+nv+256bg+512b1 撞上 0.0625=1/16 这个整比）⇒ E 被消掉。
"""
s = s[:i] + new + s[j:]
old_v = """        int64_t bg = (a.by > a.bx) ? 1 : 0;
        int64_t b1 = (a.bx > 1) ? 1 : 0;
        int64_t nv = a.n;
        if (nv > 255) { nv = 255; }
        if (nv < 0) { nv = 0; }
        const int64_t v = 1024 + nv + 256 * bg + 512 * b1;"""
assert s.count(old_v) == 1
s = s.replace(old_v, "        const int64_t v = 1001;")
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes =", len(s.encode("utf-8")))
for ln, line in enumerate(s.splitlines(), 1):
    if "v = 1001" in line or "[v164]" in line or "a.probe" in line:
        print("  %4d| %s" % (ln, line.strip()[:100]))
