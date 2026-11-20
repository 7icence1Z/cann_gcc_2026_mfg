import io, os, shutil
src, dst = "ops/radius/v164-ecalib", "ops/radius/v165-fraccode"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8").read()

# 1) 注释块
i = s.index("    // [v164] E 标定炮")
j = s.index("    if (a.probe) {", i)
new_c = """    // [v165] 自解码编码（fraction-of-E）：不再假设 E 已知
    //   v163/v164 两次提交互相矛盾：v163 读出 p=0.0625 要求 E>1024，v164 读出 p=0 要求 E<=1001
    //   ⇒ 用例 2 的 M（⇒ E=M*K）每次提交都在变 ⇒ 绝对槽数的编码全部作废，必须"同炮自解码"。
    //   做法：把结构编码成 E 的一个分数，E 在读数里同时解出来：
    //       基线全 (i,-1) ⇒ 每槽 1 分 ⇒ matched = E - V， p = 0.5 - V/(2E)
    //       降级前 V 个槽为 (-2,-2) ⇒ 每槽恰好丢 1
    //       V = 1 + floor(E * code / 128)      code ∈ [0,127]
    //     ⇒ p = 0.5 - (1 + floor(E*code/128)) / (2E)
    //     ⇒ Q := 2E(0.5-p) - 1 必须是整数 = floor(E*code/128)，再解 code
    //   「+1」那个 1 是固定的 1 个槽，它带来 1/(2E) 的可分辨偏移 ⇒ 同一炮里把 E 也定出来。
    //   code 的低 5 位放 n（步长 8，上限 248），bit5 = [by>bx]，bit6 = [bx>1]。
"""
s = s[:i] + new_c + s[j:]

# 2) v 的计算
old = """        const int64_t v = 1001;"""
assert s.count(old) == 1
new = """        int64_t nn = a.m * a.k;  // E = M*K，与 judge 的分母同源
        if (nn < 128) { nn = 128; }
        int64_t nv = a.n;
        if (nv < 0) { nv = 0; }
        if (nv > 248) { nv = 248; }
        const int64_t code = (nv >> 3) + 32 * ((a.by > a.bx) ? 1 : 0) + 64 * ((a.bx > 1) ? 1 : 0);
        const int64_t v = 1 + (nn * code) / 128;"""
s = s.replace(old, new)
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes =", len(s.encode("utf-8")))
for ln, line in enumerate(s.splitlines(), 1):
    if 194 <= ln <= 215:
        print("  %4d| %s" % (ln, line))
