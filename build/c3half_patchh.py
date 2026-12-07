# -*- coding: utf-8 -*-
"""v2374-c3half 施工脚本：从 v2373-c3fma 的 kernel 出发，
① 去掉 v2373 的 FMA 变量（shim 块 / fmaW / FMA 链 / RADIUS_SHIM_MAD 闸）—— 一个变体只改一件事；
② 装上 fp16 原生 d2 链（含每块一次 Cast、阈值 +8 ulp 加宽、6 处逐候选 fp32 复核沿用）。
只动 op_kernel/radius.cpp 一个文件；其余三文件与 v2335-us4-fma 逐字节相同。
"""
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
K = os.path.join(ROOT, 'ops', 'radius', 'v2374-c3half', 'op_kernel', 'radius.cpp')

with io.open(K, encoding='utf-8', newline='') as f:
    t = f.read()
orig_len = len(t)

# ---------------------------------------------------------------- E1: 早期 shim 块(MulAddDst) -> half 续写段
OLD_E1 = """#if defined(FPGATE_LAND)
// ===== [v2373-c3fma] 本地门禁 shim（提前声明）=====
//   本包在 d2 链（远早于 v2335 shim 所在的 L1280）就用到 `MulAddDst`，C++ 要求先声明。
//   真机不定义 `FPGATE_LAND` ⇒ 本块不编，走 CANN 头里的真接口（`v2372-nkprobe` 已在判题机执行过它）。
namespace AscendC {
inline void MulAddDst(LocalTensor<float> dst, const LocalTensor<float> &s0,
                      const LocalTensor<float> &s1, uint32_t count) {
    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}
}
#define RADIUS_SHIM_MAD 1
#endif
"""

NEW_E1 = """#if defined(FPGATE_LAND)
// ===== [v2374-c3half] 本地门禁 shim 续写段（**前移声明**）=====
//   内容**逐字搬自** build/cb01/halfw/shim_h166.h（v1606 那发跑 half 原生 d2 链用的 fp16gate 续写段，
//   当时以 43 例 × 3 列入参逐字节对拍过；只去掉它的文件头注释、并补上下面这段说明）。
//   必须提前到 L~152：本包的 fp16 链在 L~1130，远早于 v2335 自带 shim 所在的 L~1308，C++ 要求先声明。
//   真机不定义 `FPGATE_LAND` ⇒ 本块不编，half 算术与 half 版 `CompareScalar` 走 CANN 头里的真接口。
//   语义（关键）：真机 fp16 的一次运算 = 精确运算 + 一次 RNE 舍入到 half（= numpy float16 口径）⇒
//   **本地门禁真的建模 fp16 舍入**，不是宽松近似；两条独立实现（本桩 vs cb01/halfw/v1606_pre.py 的 numpy 预演）对拍。
//   三个计数器只在 half 臂里 ++ ⇒ 它们 > 0 就等于「half 原生臂真的执行了、跑了多少 lane-op」（AGENTS §9 ⑳）。
#include <cstdio>
namespace AscendC {

static long long g_h16_add = 0;     // half 加法 lane 次数（含 Adds / Add）
static long long g_h16_mul = 0;     // half 乘法 lane 次数（含 Mul）
static long long g_h16_cmp = 0;     // half 版 CompareScalar 调用次数（= half 原生臂执行的 (查询,块) 对数）
static long long g_h16_lane = 0;    // half 版 CompareScalar 累计 calCount（= Sum(alH)，用来核对 128 对齐）

// 真机 fp16 的 f32 -> f16：精确值 + 单次 RNE（含次正规、inf、nan、±0）
inline uint16_t ShimH16FromFloat(float f) {
    union { float f; uint32_t u; } cv;
    cv.f = f;
    const uint32_t u = cv.u;
    const uint16_t s = (uint16_t)((u >> 16) & 0x8000u);
    const uint32_t eu = (u >> 23) & 0xFFu;
    const uint32_t m  = u & 0x7FFFFFu;
    if (eu == 0xFFu) { return (uint16_t)(s | 0x7C00u | (m ? 0x200u : 0u)); }   // inf / nan
    const int32_t e = (int32_t)eu - 127;
    if (eu == 0u) { return s; }                        // f32 的 0/次正规（|f| < 2^-126）=> half 的 ±0
    if (e > 15) { return (uint16_t)(s | 0x7C00u); }    // 溢出 => inf
    if (e >= -14) {                                    // half 正规区：10 位尾数 + RNE
        const uint32_t keep = m >> 13;
        const uint32_t rest = m & 0x1FFFu;
        uint16_t bits = (uint16_t)(s | ((uint32_t)(e + 15) << 10) | keep);
        if (rest > 0x1000u || (rest == 0x1000u && (keep & 1u))) { bits = (uint16_t)(bits + 1u); }
        return bits;                                   // 进位到 0x7C00 = inf，正是 RNE 的正确结果
    }
    if (e < -30) { return s; }                         // 远小于 half 次正规 LSB/2 => ±0
    {   // half 次正规区：以 2^-24 为单位做 RNE
        const uint32_t mm = m | 0x800000u;
        const uint32_t shift = (uint32_t)(-e - 1);
        const uint32_t drop = (1u << shift);
        uint32_t q = mm >> shift;
        const uint32_t rem = mm & (drop - 1u);
        const uint32_t hlf = drop >> 1;
        if (rem > hlf || (rem == hlf && (q & 1u))) { ++q; }
        return (uint16_t)(s | q);
    }
}

inline half ShimH16Round(float f) { half r; r.bits = ShimH16FromFloat(f); return r; }

// ① half 算术（真机 fp16：精确运算 + 单次 RNE）
inline half operator+(half a, half b) {
    ++g_h16_add;
    return ShimH16Round(ShimHalfToFloat(a.bits) + ShimHalfToFloat(b.bits));
}
inline half operator*(half a, half b) {
    ++g_h16_mul;
    return ShimH16Round(ShimHalfToFloat(a.bits) * ShimHalfToFloat(b.bits));
}

// ② half 版 CompareScalar（掩码位序与 float 版逐位同约定：ShimMaskBit = LSB-first，v653-bitscan 真机确认）
inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<half> &src, half scalar,
                          CMPMODE m, uint32_t calCount) {
    ++g_n_vec; ++g_h16_cmp; g_h16_lane += (long long)calCount;
    uint32_t *w32 = reinterpret_cast<uint32_t *>(dst.p);
    const uint32_t words = (calCount + 31u) / 32u;
    for (uint32_t w = 0; w < words; ++w) { w32[w] = 0u; }
    const float sc = ShimHalfToFloat(scalar.bits);
    for (uint32_t i = 0; i < calCount; ++i) {
        const float a = ShimHalfToFloat(src.p[i].bits);
        bool r = false;
        switch (m) {
            case CMPMODE::LT: r = (a <  sc); break;
            case CMPMODE::LE: r = (a <= sc); break;
            case CMPMODE::GT: r = (a >  sc); break;
            case CMPMODE::GE: r = (a >= sc); break;
            case CMPMODE::EQ: r = (a == sc); break;
            case CMPMODE::NE: r = (a != sc); break;
            default:          r = false;     break;
        }
        if (r) { w32[i >> 5] |= (1u << ShimMaskBit(i)); }
    }
}

// ③ 进程退出时把计数打到 stderr（suite 抓走；不影响输出文件、不进真机）
struct ShimH16DumpK {
    ~ShimH16DumpK() {
        fprintf(stderr, "[H16] add=%lld mul=%lld cmp=%lld lane=%lld\\n",
                g_h16_add, g_h16_mul, g_h16_cmp, g_h16_lane);
    }
};
static ShimH16DumpK g_h16k_dump;

}   // namespace AscendC
#endif
"""

# ---------------------------------------------------------------- E2: fmaW -> halfW + hR2
OLD_E2 = """    const bool fmaW = (!segGate) && (DD == 2);
    //   [v2373-c3fma] D=3 一并关掉：`RadiusExactHit` 的 fp32 复算式只覆盖 (x,y) 两维（D=3 需 dz），
    //   而本包的目标格 c3 是 D=2；D=3（c1/c5/c7）保持**逐字节原链**，零暴露。
"""

NEW_E2 = """    // [v2374-c3half] 唯一变量的运行门：只对"非分段压实 ∧ D=2 ∧ r2 <= 40000 ∧ 非 B 路"换 fp16 原生链。
    //   c3/c6/c8 命中；c4/c5 的 segGate 恒真 ⇒ 走原链；D=3（c1/c5/c7）编译期不进 ⇒ **逐字节原链，零暴露**。
    //   `r2 <= 40000` 是 fp16 容量界：half 最大有限值 65504，1.02*40000 + 8ulp = 40806 < 65504 ⇒ 阈值不会变 inf。
    const bool halfW = (!segGate) && (DD == 2) && (a.r2 <= 40000.0f) && !NRC_GM_PLANE;
    // 掩码阈值：bits(half(r2*1.02)) 再 +8 ulp（正数位型随数值单调 ⇒ 加位型 = 放大阈值）。
    //   1.02 给 2% 面积余量；+8 ulp 给 half(r2*1.02) 的**向下舍入**兜底（那一档最多吃掉 0.5 ulp），
    //   而 half 链的误差界是 (4D-1)u*r2 = 7*2^-11 = 0.34% ⇒ 余量 2.78% / 0.34% = 8.2x，落在 2% 带内不被吃穿。
    uint16_t hrb = RadiusF32ToF16Bits(a.r2 * 1.02f);
    if (hrb <= 0x7BFFu) {
        const uint32_t up = (uint32_t)hrb + 8u;
        hrb = (uint16_t)(up > 0x7BFFu ? 0x7BFFu : up);   // 饱和到 half 最大有限值，绝不变 inf
    }
    const half hR2 = RadiusHalfFromBits<half>(hrb);
"""

# ---------------------------------------------------------------- E3: UB 追加两个 half 平面
OLD_E3 = """    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
"""
NEW_E3 = """    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
    // ===== [v2374-c3half] fp16 平面 c0h/c1h（各 NB*2 B = 4096 B）=====
    //   追加在 wEnd 之后；d2h/tth **不新增 UB**，直接复用 d2/tt 的地址（fp32 视图 NB*4 B 完全覆盖 NB*2 B，
    //   且两条分支运行期互斥）。总占用 hEnd <= 188 KB，越过则整条回退（return false，语义安全）。
    const uint32_t oC0H = (wEnd + 63u) & ~63u;
    const uint32_t oC1H = oC0H + (uint32_t)(NB * 2);
    const uint32_t hEnd = oC1H + (uint32_t)(NB * 2);
    if (hEnd > (188u * 1024u)) { return false; }
"""

OLD_E4 = """    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);
"""
NEW_E4 = """    LocalTensor<half>     c0h (TPosition::VECCALC, oC0H, (uint32_t)NB);
    LocalTensor<half>     c1h (TPosition::VECCALC, oC1H, (uint32_t)NB);
    LocalTensor<half>     d2h (TPosition::VECCALC, oD2,  (uint32_t)NB);   // 与 d2 同址（fp32 视图更宽）
    LocalTensor<half>     tth (TPosition::VECCALC, oTT,  (uint32_t)NB);   // 与 tt 同址；GatherMask 写 sel 时 tth 已死
    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);
"""

# ---------------------------------------------------------------- E5: 每块一次 Cast（摊销到 nq 条查询）
OLD_E5 = """                PipeBarrier<PIPE_ALL>();   // S(标量写 UB) → V(向量读 c0/c1)
            }
#endif

            for (int64_t q = 0; q < nq; ++q) {
"""
NEW_E5 = """                PipeBarrier<PIPE_ALL>();   // S(标量写 UB) → V(向量读 c0/c1)
            }
#endif
            // ===== [v2374-c3half] 每块一次：fp32 平面 -> fp16 平面（查询维复用 ⇒ 摊销到本块 nq 条查询）=====
            //   alH = al 向上取到 128 的倍数（half 下掩码按**元素**计位，1 元素 1 bit，所以 128 对齐是安全余量，
            //   不是"2 元素一槽"的配对约束）。Cast 的宽 = alH，覆盖 [al, alH) 的尾巴是上一块的残值/tail 投毒的
            //   1e30 -> fp16 变 inf => 比较为假 => 该位恒 0；而 GatherMask(nvu=al) 只读前 al 个位 ⇒ 残值**永不被读**。
            const int64_t alH = ((al + 127) >> 7) << 7;
            if (halfW) {
                Cast(c0h, c0, RoundMode::CAST_NONE, (int32_t)alH);
                Cast(c1h, c1, RoundMode::CAST_NONE, (int32_t)alH);
                PipeBarrier<PIPE_V>();
            }

            for (int64_t q = 0; q < nq; ++q) {
"""

# ---------------------------------------------------------------- E6: d2 链换成 fp16 原生
OLD_E6 = """                Adds(d2, c0, -yy0, al);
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

NEW_E6 = """                if (halfW) {
                    // ===== [v2374-c3half · 唯一变量] d2 链：fp32 -> fp16 原生（2 元素/32-bit 槽）=====
                    //   6 条 half op（Adds,Mul,Adds,Mul,Add,CompareScalar）= 3 条 fp32 等价 op-lane（字节减半）
                    //   ⇒ 与下面 fp32 的 6 条成 2.0x（这是"唯一变量=dtype"，**不含 FMA**：FMA 是另一个变量，
                    //   已在 v2373-c3fma 单发过，合成留给再下一发）。
                    //   查询坐标先按 RNE 舍到 half（与点的 Cast 同一舍入）；取负在 float 里做（对称舍入 ⇒ 等价）。
                    const half n0 = RadiusHalfFromFloat<half>(-yy0);
                    const half n1 = RadiusHalfFromFloat<half>(-yy1);
                    Adds(d2h, c0h, n0, (int32_t)alH);
                    Mul(d2h, d2h, d2h, (int32_t)alH);
                    Adds(tth, c1h, n1, (int32_t)alH);
                    Mul(tth, tth, tth, (int32_t)alH);
                    Add(d2h, d2h, tth, (int32_t)alH);
                    CompareScalar(mk8, d2h, hR2, CMPMODE::LE, (int32_t)alH);
                } else {
                    Adds(d2, c0, -yy0, al);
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
                }
"""

# ---------------------------------------------------------------- E7: 去掉 v2373 的 RADIUS_SHIM_MAD 闸
OLD_E7 = """#if !defined(RADIUS_SHIM_MAD)   // [v2373-c3fma] 已在上方提前定义 ⇒ 这里略过，避免重定义
inline void MulAddDst(LocalTensor<float> dst, const LocalTensor<float> &s0,
                      const LocalTensor<float> &s1, uint32_t count)
{
    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}
#endif
"""
NEW_E7 = """inline void MulAddDst(LocalTensor<float> dst, const LocalTensor<float> &s0,
                      const LocalTensor<float> &s1, uint32_t count)
{
    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}
"""

EDITS = [
    ('E1 early-shim->half-frag', OLD_E1, NEW_E1),
    ('E2 fmaW->halfW+hR2',        OLD_E2, NEW_E2),
    ('E3 UB half planes',         OLD_E3, NEW_E3),
    ('E4 half tensors',           OLD_E4, NEW_E4),
    ('E5 per-block Cast',         OLD_E5, NEW_E5),
    ('E6 fp16 chain',             OLD_E6, NEW_E6),
    ('E7 drop SHIM_MAD gate',     OLD_E7, NEW_E7),
]

for name, old, new in EDITS:
    n = t.count(old)
    if n != 1:
        print('FAIL %s: anchor count=%d' % (name, n))
        sys.exit(1)
    t = t.replace(old, new, 1)
    print('ok   %s' % name)

# E8: 六处复核点的门名 fmaW -> halfW
n_old = t.count('fmaW')
t = t.replace('fmaW', 'halfW')
print('ok   E8 fmaW->halfW x%d' % n_old)

# 断言：v2373 的 FMA 变量已彻底消失
for bad in ('fmaW', 'RADIUS_SHIM_MAD'):
    if bad in t:
        print('FAIL residual token %s' % bad)
        sys.exit(1)
# 真机代码里（FPGATE_LAND 之外）不许残留 MulAddDst 调用（shim 里那两处定义除外）
n_mad = t.count('MulAddDst(')
print('info MulAddDst( occurrences left = %d (expect 2: v2335 shim def + L2700 area Tile4)' % n_mad)

with io.open(K, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)

print('bytes %d -> %d (%+d)' % (orig_len, len(t), len(t) - orig_len))
print('CRLF=%d  BOM=%s' % (t.count('\r\n'), t.startswith('\ufeff')))
