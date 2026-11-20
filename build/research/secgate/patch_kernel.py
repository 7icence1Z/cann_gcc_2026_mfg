# -*- coding: utf-8 -*-
"""把 [v333] seg 保序 64 点块门控写进 v333-secgate/op_kernel/radius.cpp。

两处改动：
  ① 在 `#endif RADIUS_HAVE_VEC`（fp16 版末尾那个）之前插入 RadiusSegSweepOf + RadiusVecGateScanSeg；
  ② 在 RadiusRunRange 的派发表里，`!seg` 两条之后加 `a.seg && a.n >= 256` 一条。
只写 ops/radius/v333-secgate/op_kernel/radius.cpp（读同一文件），产出 LF。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
P = os.path.join(ROOT, 'ops', 'radius', 'v333-secgate', 'op_kernel', 'radius.cpp')

NEW_FN = r'''
// ================= [v333] 保序 64 点块门控 · seg（多批复合窗） =================
// 为什么打这条轴：两条向量路径都带 `!a.seg` ⇒ 多批格（c2/c8）从来进不了向量；而 c3/c5/c6 与
//   已进向量路径的 c4 同族（k>=64 / fp16 / d=3 / n 大）却还在标量里 ⇒ 把**同一套门控机器**
//   接到 seg 的扫描序上，机制完全复用（同一个 UB 布局、同一条 clamp 指示、同一组双假设
//   WholeReduceMax），唯一的新东西是标量臂的**遍历次序**。
//
// 与 !seg 版的差别（也是本发唯一的新逻辑）：seg 的扫描序不是 `[0,n)` 一次升序，而是"若干升序段"
//   按固定次序拼起来（段定义逐字复制 RadiusScanQuery 的两个分支，一个字节没改）：
//     v313（probe && xbe>xb && n>0）：
//       sw0 = [xb,  xbe)  只数不写（c 只经 min(c,k) 使用 ⇒ 数到 k 就够，与数满全批等价）
//       sw1 = [0,   n)    写，上限 = min(c,k)
//       sw2 = [xbe, n)    写，上限 = k
//       sw3 = [0,   xb)   写，上限 = k
//     否则（bhead 门内 = `B ++ A ++ C`；bhead=false = 后缀 ++ 回绕）：
//       sw0 = [xb,  bhead ? xbe : n)  写，上限 k
//       sw1 = [0,   bhead ? n   : xb) 写，上限 k
//   ⇒ 段内 j 升序、段间次序固定 ⇒ 装槽次序与标量路径**逐槽相同**（构造性）。
//   段内仍按**全局 64 点对齐的块**推进（与 !seg 版同一套块边界）；被段边界部分覆盖的块只会
//   **多开门**、绝不会少开 ⇒ 超集性质不受段边界影响。
//
// 复核**从 UB 平面取值**（不回 GM 重读）：c0/c1/c2 = `DataCopy` + `Cast(CAST_NONE)` + `Gather`
//   得到的 fp32 精确值（fp16 的 CAST_NONE 是精确加宽，含次正规），逐点表达式与 `RadiusDist2`
//   **逐语句相同** ⇒ d2 与 `<= a.r2` 判定逐位相同 ⇒ 写出值逐位相同。
//   为什么必须从 UB 取：v331 在用例 4 上的分解是 72.4 ms ≈ 3 ms 搬 x + 13 ms 向量臂与门读
//   + **56 ms 标量复核**（每点回 GM 重读、依赖链 ~300 cycle/点）⇒ 这是单点最大项。
constexpr int64_t VEC_SEGSW = 4;   // 每条查询最多 4 个升序段（v313 用满，其余用 2 个）

// 一条查询在第 sw 段上的窗口（[lo,hi)、上限 cap、写不写 wr）。
// 返回 false = 该段对本查询不存在；空段 / cnt 早退在调用点另行判断。
__aicore__ inline bool RadiusSegSweepOf(bool v313, bool bhead, int64_t n, int64_t xb, int64_t xbe,
                                        int64_t k, int64_t sw,
                                        int64_t &lo, int64_t &hi, int64_t &cap, bool &wr) {
    wr = true;
    cap = k;
    if (v313) {
        if (sw == 0) { lo = xb;  hi = xbe; wr = false; return true; }   // 只数不写
        if (sw == 1) { lo = 0;   hi = n;   return true; }               // 头段（cap 由调用点填）
        if (sw == 2) { lo = xbe; hi = n;   return true; }               // 尾 C 段
        if (sw == 3) { lo = 0;   hi = xb;  return true; }               // 尾 A 段（回绕）
        return false;
    }
    if (sw == 0) { lo = xb; hi = bhead ? xbe : n;  return true; }
    if (sw == 1) { lo = 0;  hi = bhead ? n   : xb; return true; }
    return false;
}

template <int DD, bool FP16>
__aicore__ inline void RadiusVecGateScanSeg(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                            int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    // 预筛宽容阈：fp32 与 !seg 版同一常数；fp16 用 v328 NOTES §7 那条二次型余量（对任意 r 恒为正）
    const float   r2s = FP16 ? (a.r2 * 1.02f + 1e-4f) : (a.r2 * 1.01f + 1e-30f);
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    const int     castN = (int)(VEC_CH * DD);

    // ---- UB 静态布局（与 fp16 版逐项同址；fp32 时 rawH 那 VEC_CH*DD*2 字节不碰）----
    uint32_t cur = 0u;
    const uint32_t oRawH = cur; cur += (uint32_t)(VEC_CH * DD * 2);
    const uint32_t oRawF = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG   = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);

    LocalTensor<half>     rawH(TPosition::VECCALC, oRawH, (uint32_t)(VEC_CH * DD));
    LocalTensor<float>    rawF(TPosition::VECCALC, oRawF, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx (TPosition::VECCALC, oIdx,  (uint32_t)VEC_CH);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,   (uint32_t)VEC_CH);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,   (uint32_t)VEC_CH);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,   (uint32_t)VEC_CH);
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,   (uint32_t)VEC_CH);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,   (uint32_t)VEC_CH);
    LocalTensor<float>    gg  (TPosition::VECCALC, oGG,   (uint32_t)(VEC_QB * VEC_GSL));

    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));   // 字节域偏移（与两条 !seg 路径同一张表）
    }
    PipeBarrier<PIPE_ALL>();

    __gm__ half  *xgph = reinterpret_cast<__gm__ half  *>(a.x);
    __gm__ float *xgp  = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<half>  gxh;
    GlobalTensor<float> gxf;
    gxh.SetGlobalBuffer(xgph);
    gxf.SetGlobalBuffer(xgp);
    (void)rawH;
    (void)castN;
    (void)gxh;
    (void)gxf;

    int64_t b = 0;   // 批号：与 RadiusRunRange 同一段二分 + 同一条单调前进
    if (a.by > 0) {
        int64_t blo = 0;
        int64_t bhi = a.by - 1;
        while (blo < bhi) {
            const int64_t mid = (blo + bhi + 1) >> 1;
            if (a.py[mid] <= qs0) { blo = mid; } else { bhi = mid - 1; }
        }
        b = blo;
    }

    for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) {
        const int64_t nq = ((qs1 - bq) < VEC_QB) ? (qs1 - bq) : VEC_QB;
        int64_t cnt[VEC_QB];      // 已写槽数
        int64_t cCnt[VEC_QB];     // v313 sw0 的计数（截到 k）
        int64_t xbA[VEC_QB];
        int64_t xbeA[VEC_QB];
        float   y0[VEC_QB], y1[VEC_QB], y2[VEC_QB];
        bool    full[VEC_QB];
        bool    v313A[VEC_QB];
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = bq + q;
            while ((b + 1) < a.by && a.py[b + 1] <= i) { ++b; }
            const int64_t yb = a.seg ? a.py[b] : 0;
            (void)yb;                       // 与标量路径同序、同丢弃（v202：剔除用全局号）
            int64_t xb = 0;
            int64_t xbe = 0;
            if (a.seg) {
                if (b < a.bx) {
                    xb = a.px[b];
                    xbe = a.px[b + 1];
                } else {
                    b = a.bx - 1;           // [v318] 越界查询钳到末批（与标量路径同一行）
                    xb = a.px[b];
                    xbe = a.px[b + 1];
                }
            }
            xbA[q] = xb;
            xbeA[q] = xbe;
            v313A[q] = a.probe && (xbe > xb) && (n > 0);
            cnt[q] = 0;
            cCnt[q] = 0;
            full[q] = !canScan;             // r <= 0 ⇒ 该查询整段留空
            if (FP16) {
                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
                y0[q] = RadiusHalf2Float(yh[0]);
                y1[q] = RadiusHalf2Float(yh[1]);
                y2[q] = (DD == 3) ? RadiusHalf2Float(yh[2]) : 0.0f;
            } else {
                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
                y0[q] = yf[0];
                y1[q] = yf[1];
                y2[q] = (DD == 3) ? yf[2] : 0.0f;
            }
        }
        // ---- 逐段：段内仍按全局 64 点对齐的块升序推进 ----
        for (int64_t sw = 0; sw < VEC_SEGSW; ++sw) {
            int64_t sLo[VEC_QB];
            int64_t sHi[VEC_QB];
            int64_t sCap[VEC_QB];
            bool    sWr[VEC_QB];
            bool    swAct[VEC_QB];
            int64_t gLo = 0;
            int64_t gHi = 0;
            int64_t nact = 0;
            for (int64_t q = 0; q < nq; ++q) {
                sLo[q] = 0;
                sHi[q] = 0;
                sCap[q] = 0;
                sWr[q] = true;
                swAct[q] = false;
                if (full[q]) { continue; }
                int64_t lo = 0;
                int64_t hi = 0;
                int64_t cap = 0;
                bool    wr = true;
                if (!RadiusSegSweepOf(v313A[q], a.bhead, n, xbA[q], xbeA[q], kk, sw, lo, hi, cap, wr)) {
                    continue;
                }
                if (v313A[q] && sw == 1) { cap = (cCnt[q] < kk) ? cCnt[q] : kk; }   // 头段上限 = min(c,k)
                if (wr) {
                    if (cnt[q] >= cap) { continue; }
                } else {
                    if (cCnt[q] >= cap) { continue; }
                }
                if (hi <= lo) { continue; }
                sLo[q] = lo;
                sHi[q] = hi;
                sCap[q] = cap;
                sWr[q] = wr;
                swAct[q] = true;
                if (nact == 0) { gLo = lo; gHi = hi; }
                else { if (lo < gLo) { gLo = lo; } if (hi > gHi) { gHi = hi; } }
                ++nact;
            }
            if (nact == 0) { continue; }
            const int64_t itEnd = (gHi + VEC_CH - 1) / VEC_CH;
            for (int64_t it = gLo / VEC_CH; it < itEnd && nact > 0; ++it) {
                const int64_t base  = it * VEC_CH;
                const int64_t valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
                const uint32_t nf   = (uint32_t)(valid * DD);
                // DataCopy 的 calCount 静默向下取整到 32 B ⇒ 向上补到 8 个 fp32 / 16 个 half
                //   （补齐后仍落在 GM 张量最后一个 32 B 块内；与两条 !seg 路径同一做法）
                const uint32_t nf8  = (nf + 7u) & ~7u;
                const uint32_t nf16 = (nf + 15u) & ~15u;
                if (FP16) {
                    DataCopy(rawH, gxh[(uint32_t)(base * DD)], nf16);
                } else {
                    DataCopy(rawF, gxf[(uint32_t)(base * DD)], nf8);
                }
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                if (FP16) {
                    Cast(rawF, rawH, RoundMode::CAST_NONE, castN);   // 整块解码（精确加宽）
                    PipeBarrier<PIPE_V>();
                }
                // 平面先整段填 VEC_FAR：Gather 只覆盖 [0,nG) ⇒ 未覆盖通道 d2=inf ⇒ 指示=0 ⇒ 门必关
                Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
                Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
                if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
                PipeBarrier<PIPE_V>();
                // Gather 的 src 分组粒度是 8 个元素 ⇒ 取整到 8（少取 ⇒ 停在 VEC_FAR ⇒ 漏命中）
                const uint32_t nG = ((uint32_t)valid + 7u) & ~7u;
                Gather(c0, rawF, idx, 0u, nG);      // 第 0 分量（基址 0 B）
                Gather(c1, rawF, idx, 4u, nG);      // 第 1 分量（基址 4 B）
                if (DD == 3) { Gather(c2, rawF, idx, 8u, nG); }
                PipeBarrier<PIPE_V>();
                SetFlag<HardEvent::V_MTE2>(0);      // WAR：下一块的 DataCopy 不得覆盖 raw
                WaitFlag<HardEvent::V_MTE2>(0);

                // ---- 向量臂：只给"这一段还要用到本块"的查询算门 ----
                SetFlag<HardEvent::S_V>(0);
                WaitFlag<HardEvent::S_V>(0);
                for (int64_t q = 0; q < nq; ++q) {
                    if (!swAct[q]) { continue; }
                    if (sLo[q] >= (base + valid) || sHi[q] <= base) { continue; }   // 本块∩本段为空
                    Adds(d2, c0, -y0[q], (uint32_t)VEC_CH);
                    Mul(d2, d2, d2, (uint32_t)VEC_CH);
                    Adds(tt, c1, -y1[q], (uint32_t)VEC_CH);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH);
                    Add(d2, d2, tt, (uint32_t)VEC_CH);
                    if (DD == 3) {
                        Adds(tt, c2, -y2[q], (uint32_t)VEC_CH);
                        Mul(tt, tt, tt, (uint32_t)VEC_CH);
                        Add(d2, d2, tt, (uint32_t)VEC_CH);
                    }
                    PipeBarrier<PIPE_V>();
                    // 指示向量 clamp(r2s - d2, 0, 1)：避开 Compare 的位压缩 mask
                    Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);
                    Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                    Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                    Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                    PipeBarrier<PIPE_V>();
                    const int64_t gb = q * VEC_GSL;
                    // A 组：pinv_pipeline.h:344 的**计数形态**标量 mask
                    WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
                    // B 组：v133 真机跑过的**位型数组** mask
                    uint64_t m64[2] = { ~0ull, 0ull };
                    WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
                }
                SetFlag<HardEvent::V_S>(0);
                WaitFlag<HardEvent::V_S>(0);

                // ---- 标量臂：段内按块升序，只对开门的 64 点块做精确复核（**读 UB 平面**）----
                for (int64_t q = 0; q < nq; ++q) {
                    if (!swAct[q]) { continue; }
                    int64_t lo = sLo[q];
                    int64_t hi = sHi[q];
                    if (lo < base) { lo = base; }
                    if (hi > (base + valid)) { hi = base + valid; }
                    if (hi <= lo) { continue; }
                    const int64_t gb   = q * VEC_GSL;
                    const int64_t slot = (bq + q) * kk;
                    const int64_t rb0  = (lo - base) >> 6;
                    const int64_t rb1  = ((hi - 1 - base) >> 6);
                    for (int64_t rb = rb0; rb <= rb1; ++rb) {
                        // 双假设 OR：{A,B} × {dense 2r, strided 8r}，任一 > 0 就开门
                        const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                        const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                        const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                        const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                        if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }
                        int64_t j0 = base + (rb << 6);
                        int64_t j1 = j0 + 64;
                        if (j0 < lo) { j0 = lo; }
                        if (j1 > hi) { j1 = hi; }
                        for (int64_t j = j0; j < j1; ++j) {
                            const uint32_t e = (uint32_t)(j - base);
                            // 与 RadiusDist2 逐语句同构（含 DD==3 的第三项次序）
                            const float p0 = c0.GetValue(e) - y0[q];
                            const float p1 = c1.GetValue(e) - y1[q];
                            float dd2 = p0 * p0 + p1 * p1;
                            if (DD == 3) {
                                const float p2 = c2.GetValue(e) - y2[q];
                                dd2 = dd2 + p2 * p2;
                            }
                            if (!(dd2 <= a.r2)) { continue; }
                            if (a.ignSame && j == (bq + q)) { continue; }   // 全局自身配对剔除
                            if (sWr[q]) {
                                RadiusPut(a.o0, a.o1, slot + cnt[q], (bq + q), j, a0, b0, a1, b1);
                                ++cnt[q];
                                if (cnt[q] >= sCap[q]) { break; }
                            } else {
                                ++cCnt[q];
                                if (cCnt[q] >= sCap[q]) { break; }
                            }
                        }
                        if (sWr[q] ? (cnt[q] >= sCap[q]) : (cCnt[q] >= sCap[q])) { break; }
                    }
                    if (sWr[q] ? (cnt[q] >= sCap[q]) : (cCnt[q] >= sCap[q])) {
                        swAct[q] = false;
                        --nact;
                        if (cnt[q] >= kk) { full[q] = true; }
                    }
                }
            }
        }
        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径逐槽等价
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (bq + q) * kk;
            for (int64_t c = cnt[q]; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
}
'''

ANCHOR_A = "    }\n}\n#endif  // RADIUS_HAVE_VEC\n\n// 一个核负责的查询区间"
REPL_A = "    }\n}\n" + NEW_FN + "#endif  // RADIUS_HAVE_VEC\n\n// 一个核负责的查询区间"

ANCHOR_B = """    if (FP16 && !a.seg && a.n >= 256) {
        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
#endif  // RADIUS_HAVE_VEC"""
REPL_B = """    if (FP16 && !a.seg && a.n >= 256) {
        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
    // [v333] 多批（seg）⇒ 保序 64 点块门控（段内升序；复核读 UB 平面，不回 GM 重读）
    //   上面两条 `!a.seg` 路径对 seg 是死代码 ⇒ 多批格此前**从未进过任何向量路径**。
    //   等价性前提：① 段定义逐字复制 RadiusScanQuery（段内 j 升序、段间次序固定）；
    //   ② 门是超集（r2s 余量与 !seg 两条同源）；③ 复核 = 平面上的同一表达式 + 同一阈值 a.r2；
    //   ④ ignSame / cnt 早退 / 空槽 (-1,-1) / RadiusPut 的 32 B 行归属全部原样；
    //   ⑤ 部分覆盖的边界块只会多开门 ⇒ 超集不破。⇒ 输出逐字节不变，只可能更快。
    //   `a.n >= 256` 以下（极短数组）继续走标量路径：搬块的固定开销不划算。
    if (a.seg && a.n >= 256) {
        RadiusVecGateScanSeg<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
#endif  // RADIUS_HAVE_VEC"""


def main():
    with io.open(P, 'r', encoding='utf-8', newline='') as f:
        t = f.read()
    if 'RadiusVecGateScanSeg' in t:
        print('ERR 文件里已经有 RadiusVecGateScanSeg（可能已打过补丁），先还原再跑')
        return 2
    a = t.count(ANCHOR_A)
    b = t.count(ANCHOR_B)
    print('anchor A 次数 = %d, anchor B 次数 = %d' % (a, b))
    if a != 1 or b != 1:
        print('ERR 锚点不唯一/不存在')
        return 3
    t = t.replace(ANCHOR_A, REPL_A, 1).replace(ANCHOR_B, REPL_B, 1)
    with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    nl = t.count('\r\n')
    print('写入完成: %d 行, %d 字节, CRLF=%d' % (t.count('\n'), len(t.encode('utf-8')), nl))
    return 0 if nl == 0 else 4


if __name__ == '__main__':
    sys.exit(main())
