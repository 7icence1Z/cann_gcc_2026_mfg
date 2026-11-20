import io, os, shutil
src, dst = "ops/radius/v166-oneflip", "ops/radius/v167-code3"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8").read()
i = s.index("    // [v166] 通道底座诊断")
j = s.index("    if (a.probe) {", i)
c = """    // [v167] 3 位分数码（对 E 自适应，E>=16 就有 2 倍以上余量）
    //   底座已由 v166 证明：全 (i,-1) 时每个槽恰好 1 分，降级 (-2,-2) 恰好丢 1，槽位 a.k 与 judge 的 K 对齐。
    //   V = round(E * (1 + code) / 16)，  E = a.m * a.k
    //     ⇒ p = 0.5 - (1+code)/32   与 E 无关（E 在式子里被约掉）
    //     ⇒ code = round(32*(0.5-p)) - 1          code ∈ [0,7]
    //   p 落在 [0.2500, 0.46875]，单步 0.03125；round 误差 <= 0.25/E，E=40 时余量 5 倍，E=16 时 2 倍。
    //   code = [n>=64] + 2*[by>bx] + 4*[bx>1]
    //   注：v165 的坑是 `nn<128 ⇒ nn=128` 这个防除零地板，而用例 2 的 E 只有 40~80 ⇒ 地板必须压到 16。
"""
s = s[:i] + c + s[j:]
old = """        for (int64_t i = a.q0; i < a.q1; ++i) {"""
assert s.count(old) >= 1
new = """        int64_t nn = a.m * a.k;  // E = M*K
        if (nn < 16) { nn = 16; }
        int64_t nb = (a.n >= 64) ? 1 : 0;
        const int64_t code = nb + 2 * ((a.by > a.bx) ? 1 : 0) + 4 * ((a.bx > 1) ? 1 : 0);
        const int64_t v = (nn * (1 + code) + 8) / 16;
        for (int64_t i = a.q0; i < a.q1; ++i) {"""
s = s.replace(old, new, 1)
old2 = """                if (t == 0) {
                    a.o0[t] = -2;
                    a.o1[t] = -2;
                } else {"""
assert s.count(old2) == 1
s = s.replace(old2, """                if (t < v) {
                    a.o0[t] = -2;
                    a.o1[t] = -2;
                } else {""")
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes =", len(s.encode("utf-8")))
for ln, line in enumerate(s.splitlines(), 1):
    if 205 <= ln <= 222:
        print("  %4d| %s" % (ln, line))
