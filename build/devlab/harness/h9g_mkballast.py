#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""h9g_mkballast.py <src> <out> <B|C> <N>
体积砝码：把 N 条不可折叠的标量链注入 v373 内核。
  B: 注入 RadiusGridScan 模板体首部 => 随每个实例化复制，落进执行符号 Radius_*_0/_1 内部
  C: 注入独立 __aicore__ noinline 函数（1 份），由同一不透明谓词调用 => 总镜像变大，执行符号只多 call

v1 失败原因（实测）：`a.n == 0xFFFFFFFEu` 被范围分析证明不可达，整段被 DCE，符号反而小 1596 B。
v2 改用 64 位乘法哈希不透明谓词：乘法和异或都回绕，任何值都可达 => 编译器无法证明假。
"""
import sys, io

src, out, arm, N = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])

# 不透明谓词：回绕乘法哈希，不可被范围分析证伪
PRED = ("((((uint64_t)a.n * 0x9E3779B97F4A7C15ull) ^ ((uint64_t)a.k * 0xC2B2AE3D27D4EB4Full))"
        " * 0xFF51AFD7ED558CCDull) == 0x5A17C3D9E4B8602Full")

def body(n, ind):
    L = [ind + "uint64_t s_ = (uint64_t)a.n * 0x9E3779B97F4A7C15ull + 0x1234u;"]
    for i in range(n):
        a = (0x9E3779B97F4A7C15 ^ ((i * 0x2545F4914F6CDD1D) & 0xFFFFFFFFFFFFFFFF)) & 0xFFFFFFFFFFFFFFFF
        b = (0x7F4A7C15 + i * 7919) & 0xFFFFFFFFFFFFFFFF
        L.append(ind + "s_ = (s_ ^ 0x%016Xull) * 0x%016Xull + 0x%016Xull;" % (a, 0xC2B2AE3D27D4EB4F ^ (i & 0xFF), b))
        if (i & 31) == 31:
            L.append(ind + "if (s_ == 0x%016Xull) { s_ += %dull; }" % ((0xA5A5A5A5A5A5A5A5 ^ (i * 0x10001)) & 0xFFFFFFFFFFFFFFFF, i + 1))
    L.append(ind + "a.o0[0] = (int64_t)s_;   // 观测副作用，防 DCE")
    return L

txt = io.open(src, 'r', encoding='utf-8', newline='').read()
assert '\r' not in txt, 'must be LF'
anchor = "    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);\n"
assert txt.count(anchor) == 1, ('anchor', txt.count(anchor))

if arm == 'B':
    blk = ["\n    // [MIRROR-B] 体积砝码：注入执行符号内部，运行期永不进入\n",
           "    if (%s) {\n" % PRED]
    blk += [x + "\n" for x in body(N, "        ")]
    blk.append("    }\n")
    txt = txt.replace(anchor, anchor + "".join(blk), 1)
elif arm == 'C':
    fn = ["\n// [MIRROR-C] 体积砝码：独立 __aicore__ noinline 符号，执行符号不变\n",
          "__aicore__ __attribute__((noinline)) static void RadiusMirrorBallastC(const RadiusCoreArgs &a) {\n"]
    fn += [x + "\n" for x in body(N, "    ")]
    fn.append("}\n")
    d = ("template <int DD, bool FP16>\n"
         "__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,")
    assert txt.count(d) == 1, ('defanchor', txt.count(d))
    txt = txt.replace(d, "".join(fn) + d, 1)
    txt = txt.replace(anchor, anchor + "    if (%s) { RadiusMirrorBallastC(a); }\n" % PRED, 1)
else:
    raise SystemExit('arm must be B or C')

assert '\r' not in txt
io.open(out, 'w', encoding='utf-8', newline='').write(txt)
print("WROTE %s arm=%s N=%d bytes=%d" % (out, arm, N, len(txt.encode())))
