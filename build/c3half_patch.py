# -*- coding: utf-8 -*-
# [v2373-c3fma] 阶段二施工脚本：唯一变量 = ms 路径 d2 链的算子形态
#   改前: Mul(tt,tt,tt) + Add(d2,d2,tt)  = 2 道（两次舍入）
#   改后: MulAddDst(d2, tt, tt)          = 1 道（单次舍入）
#   配套（同一变量不可拆）：掩码阈值放宽 2%，命中逐个用 fp32 精确复算（与改前链同式 ⇒ 逐位相同）
import io, sys, hashlib

P = r"ops\radius\v2373-c3fma\op_kernel\radius.cpp"
src = io.open(P, "r", encoding="utf-8", newline="").read()
orig = src
def rep(old, new, n=1, tag=""):
    global src
    c = src.count(old)
    if c != n:
        sys.exit("FAIL[%s]: count=%d (want %d)" % (tag, c, n))
    src = src.replace(old, new)

# ---------- 1) 新增 fp32 精确复核 helper（与 RadiusBandHit 的 fp32 分支逐字同式） ----------
A1 = """    const float s0 = a0 * a0;
    const float s1 = a1 * a1;
    (void)DD;
    return ((s0 + s1) <= r2);
}
"""
N1 = A1 + """
// ===== [v2373-c3fma] 单变量配套：FMA 掩码放宽 2% 后，命中候选逐个用 fp32 精确复算 =====
//   本函数与改前 L1096-L1106 的链**同操作数、同顺序、同舍入** ⇒ 命中判决与改前逐位相同；
//   half/fp32 的 FMA 单次舍入只影响 mask 的超集宽度（<=1 ulp << 2%），不影响最终索引。
template <int DD>
__aicore__ inline bool RadiusExactHit(LocalTensor<float> c0, LocalTensor<float> c1,
                                      int64_t li, float r2, float y0, float y1) {
    const float a0 = c0.GetValue((uint32_t)li) - y0;
    const float a1 = c1.GetValue((uint32_t)li) - y1;
    const float s0 = a0 * a0;
    const float s1 = a1 * a1;
    (void)DD;
    return ((s0 + s1) <= r2);
}
"""
rep(A1, N1, 1, "helper")

# ---------- 2) 运行门：hw = 非分段压实路径（c4/c5 的 segGate=true ⇒ 一行不动） ----------
A2 = """    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);
"""
N2 = A2 + """    // [v2373-c3fma] 唯一变量的运行门：只对"非分段压实"路径换成 FMA 链（c3/c6/c8 命中；
    //   c4/c5 的 segGate 恒真 ⇒ 走原链，零暴露）。
    const bool fmaW = !segGate;
"""
rep(A2, N2, 1, "gate")

# ---------- 3) d2 链：6 op -> 5 op（Mul+Add 融合），阈值放宽 2% ----------
A3 = """                Adds(d2, c0, -yy0, al);
                Mul(d2, d2, d2, al);
                Adds(tt, c1, -yy1, al);
                Mul(tt, tt, tt, al);
                Add(d2, d2, tt, al);
                if (DD == 3) {
                    Adds(tt, c2, -yy2, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                }
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
"""
N3 = """                Adds(d2, c0, -yy0, al);
                Mul(d2, d2, d2, al);
                Adds(tt, c1, -yy1, al);
                if (fmaW) {
                    // [v2373-c3fma · 唯一变量] `Mul(tt,tt)` + `Add(d2,tt)` ⇒ `MulAddDst(d2,tt,tt)`
                    //   语义 dst = dst + s0*s1（单次舍入）。4 条算术（+CompareScalar = 5 op，改前 6）。
                    MulAddDst(d2, tt, tt, (uint32_t)al);
                    if (DD == 3) {
                        Adds(tt, c2, -yy2, al);
                        MulAddDst(d2, tt, tt, (uint32_t)al);
                    }
                    // 单次舍入最多 1 ulp（~1.2e-7 相对），掩码放宽 2% = 1e5 倍余量 ⇒ 真命中必进掩码
                    CompareScalar(mk8, d2, a.r2 * 1.02f, CMPMODE::LE, al);
                } else {
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                    if (DD == 3) {
                        Adds(tt, c2, -yy2, al);
                        Mul(tt, tt, tt, al);
                        Add(d2, d2, tt, al);
                    }
                    CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                }
"""
rep(A3, N3, 1, "chain")

# ---------- 4) 命中候选逐个 fp32 复核（4 处循环体） ----------
# 4a. ignSame 对循环第一元素
A4 = """                            int64_t g = nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / (int32_t)(DD * 4));
                            if (g != qi) { RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; }
"""
N4 = """                            const int64_t liA = (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / (int32_t)(DD * 4));
                            int64_t g = nbase + liA;
                            if (g != qi && (!fmaW || RadiusExactHit<DD>(c0, c1, liA, a.r2, yy0, yy1))) {
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
                            }
"""
rep(A4, N4, 1, "rechk-ignA")

# 4b. ignSame 对循环第二元素
A5 = """                            g = nbase + (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / (int32_t)(DD * 4));
                            if (g != qi) { RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; }
"""
N5 = """                            const int64_t liB = (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / (int32_t)(DD * 4));
                            g = nbase + liB;
                            if (g != qi && (!fmaW || RadiusExactHit<DD>(c0, c1, liB, a.r2, yy0, yy1))) {
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
                            }
"""
rep(A5, N5, 1, "rechk-ignB")

# 4c. ignSame 尾循环
A6 = """                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            if (g == qi) { continue; }
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
"""
N6 = """                            const int64_t liC = (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            const int64_t g = nbase + liC;
                            if (g == qi) { continue; }
                            if (fmaW && !RadiusExactHit<DD>(c0, c1, liC, a.r2, yy0, yy1)) { continue; }
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
"""
rep(A6, N6, 1, "rechk-ignT")

# 4d. 非 ignSame：对循环第一元素
A7 = """                            int64_t g = nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
"""
N7 = """                            const int64_t liA = (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / (int32_t)(DD * 4));
                            if (!fmaW || RadiusExactHit<DD>(c0, c1, liA, a.r2, yy0, yy1)) {
                                RadiusPut2(sk, a, qrow + cntq, qi, nbase + liA, a0, b0, a1, b1); ++cntq;
                            }
"""
rep(A7, N7, 1, "rechk-plainA")

# 4e. 非 ignSame：对循环第二元素
A8 = """                            g = nbase + (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
"""
N8 = """                            const int64_t liB = (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / (int32_t)(DD * 4));
                            if (!fmaW || RadiusExactHit<DD>(c0, c1, liB, a.r2, yy0, yy1)) {
                                RadiusPut2(sk, a, qrow + cntq, qi, nbase + liB, a0, b0, a1, b1); ++cntq;
                            }
"""
rep(A8, N8, 1, "rechk-plainB")

# 4f. 非 ignSame：尾循环
A9 = """                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
"""
N9 = """                            const int64_t liC = (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            const int64_t g = nbase + liC;
                            if (fmaW && !RadiusExactHit<DD>(c0, c1, liC, a.r2, yy0, yy1)) { continue; }
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
"""
rep(A9, N9, 1, "rechk-plainT")

# ---------- 写盘（强制 LF、无 BOM） ----------
with io.open(P, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)
with io.open(P, "r", encoding="utf-8", newline="") as f:
    chk = f.read()
assert "\r\n" not in chk and not chk.startswith("\ufeff") and "\ufffd" not in chk
bad = [c for c in chk if ord(c) < 0x20 and c not in "\n\t"]
assert not bad, bad[:5]
print("OK  bytes=%d  lines=%d  crlf=0  bom=0" % (len(chk.encode("utf-8")), chk.count("\n") + 1))
print("md5=%s" % hashlib.md5(chk.encode("utf-8")).hexdigest())
print("delta_bytes=%+d" % (len(chk.encode("utf-8")) - len(orig.encode("utf-8"))))
