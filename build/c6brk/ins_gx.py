# -*- coding: utf-8 -*-
"""把 [v2595-c6gxw] 的 `RadiusTile4GX` 三块补丁写进包内 kernel（幂等：已存在就拒绝）。

三块：
  A. 本地门禁 shim 补丁（`#if defined(FPGATE_LAND)`）：int32 `CompareScalar`；
     以及只在没拼 `shim_sort.h` 的 TU（= `_suite_vec.py`）里补 `Sort32/MrgSortSrcList/MrgSort`。
  B. `RadiusTile4GX<DD,FP16>` 函数体（插在 `RadiusTile4Scan` 之前）。
  C. `RadiusRunRange` 里的一行门（插在 `RadiusTile4Scan<DD,false>` 调用之前）。

写盘：`newline='\n'`（Windows 上必须显式给，否则 CRLF 会被 pre_submit A6 拦）。
"""
import io
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
K = ROOT + r'\ops\radius\v2595-c6gxw\op_kernel\radius.cpp'

# ------------------------------------------------------------------ A: shim
SHIM = r'''
// ===== [v2595-c6gxw] 本地门禁 shim 补丁（只对本地 g++ TU 生效；真机不定义 `FPGATE_LAND`）=====
#if defined(FPGATE_LAND)
// 本地桩 `enum class HardEvent` 没有 `MTE2_S`（父包 L3092 用了它）⇒ 只在本地把名字接到 `MTE2_V`。
// 桩把所有同步都建模成空操作，接哪一档都不改语义；**真机 CANN 头里有真枚举，本行不触发**。
#ifndef MTE2_S
#define MTE2_S MTE2_V
#endif
namespace AscendC {
// int32 版 `CompareScalar`：分桶用（`gbi == b`）。真机签名与 float 版同形，判题机走 CANN 头。
inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<int32_t> &src, int32_t scalar,
                          CMPMODE m, uint32_t calCount) {
    uint32_t *w32 = reinterpret_cast<uint32_t *>(dst.p);
    const uint32_t words = (calCount + 31u) / 32u;
    for (uint32_t w = 0; w < words; ++w) { w32[w] = 0u; }
    for (uint32_t i = 0; i < calCount; ++i) {
        const int32_t a = src.p[i];
        bool r = false;
        switch (m) {
            case CMPMODE::LT: r = (a <  scalar); break;
            case CMPMODE::LE: r = (a <= scalar); break;
            case CMPMODE::GT: r = (a >  scalar); break;
            case CMPMODE::GE: r = (a >= scalar); break;
            case CMPMODE::EQ: r = (a == scalar); break;
            case CMPMODE::NE: r = (a != scalar); break;
            default:          r = false;         break;
        }
        if (r) { w32[i >> 5] |= (1u << (i & 31u)); }
    }
}
}
#endif

// ===== [v2595-c6gxw] 排序族补丁：只在「TU 里没拼 `build/v2202_suite/shim_sort.h`」时生效 =====
//   `_suite_vec.py` 用的是冻结 `shim2dt.h`（无排序模型）⇒ 父包与任何含 CSR 排序臂的包在那里都编不过
//   （父包同样是 `'MrgSortSrcList' was not declared`）。本块让**本包**在那套 TU 下也能编，语义逐字照抄
//   `shim_sort.h`（降序、等值保序、8 B 交错对）。`run_suite.py` 已拼 shim_sort ⇒ 宏已定义 ⇒ 本块不编。
#if defined(FPGATE_LAND) && !defined(V2202_SUITE_SHIM_SORT_H)
namespace AscendC {
template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> t[4];
    MrgSortSrcList(const LocalTensor<T> &a, const LocalTensor<T> &b,
                   const LocalTensor<T> &c, const LocalTensor<T> &d) {
        t[0] = a; t[1] = b; t[2] = c; t[3] = d;
    }
};
template <typename T>
inline void Sort32(const LocalTensor<T> &dstValueIndex, const LocalTensor<T> &srcValue,
                   const LocalTensor<uint32_t> &srcIndex, int32_t repeatTimes) {
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    for (int32_t r = 0; r < repeatTimes; ++r) {
        const uint32_t so = (uint32_t)r * 32u;
        const uint32_t dof = (uint32_t)r * 64u;
        uint32_t ord[32];
        for (uint32_t i = 0; i < 32u; ++i) { ord[i] = i; }
        for (uint32_t i = 1; i < 32u; ++i) {
            const uint32_t key = ord[i];
            const float kv = (float)srcValue.p[so + key];
            uint32_t j = i;
            while (j > 0u && (float)srcValue.p[so + ord[j - 1u]] < kv) { ord[j] = ord[j - 1u]; --j; }
            ord[j] = key;
        }
        for (uint32_t i = 0; i < 32u; ++i) {
            const uint32_t o = ord[i];
            dstValueIndex.p[dof + 2u * i] = srcValue.p[so + o];
            d32.p[dof + 2u * i + 1u] = srcIndex.p[so + o];
        }
    }
}
template <typename T, bool isFullSort, typename TC, typename TS>
inline void MrgSort(const LocalTensor<T> &dstValueIndex, const MrgSortSrcList<T> &srcList,
                    const TC &elemCountList, TS &sortedNum, uint16_t validBit, uint32_t repeatTimes) {
    (void)isFullSort;
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    LocalTensor<uint32_t> s32[4];
    for (uint32_t k = 0; k < 4u; ++k) { s32[k] = srcList.t[k].template ReinterpretCast<uint32_t>(); }
    uint32_t cnt[4] = {0u, 0u, 0u, 0u};
    for (uint32_t k = 0; k < 4u; ++k) {
        if (((validBit >> k) & 1u) != 0u) { cnt[k] = (uint32_t)elemCountList[k]; }
    }
    const uint32_t total = cnt[0] + cnt[1] + cnt[2] + cnt[3];
    uint32_t dstOff = 0u;
    for (uint32_t rep = 0; rep < repeatTimes; ++rep) {
        uint32_t cur[4] = {0u, 0u, 0u, 0u};
        for (uint32_t o = 0; o < total; ++o) {
            int32_t best = -1;
            for (uint32_t k = 0; k < 4u; ++k) {
                if (cur[k] >= cnt[k]) { continue; }
                const float kv = (float)srcList.t[k].p[cur[k] * 2u];
                if (best < 0 || kv > (float)srcList.t[(uint32_t)best].p[cur[(uint32_t)best] * 2u]) {
                    best = (int32_t)k;
                }
            }
            const uint32_t b = (uint32_t)best;
            dstValueIndex.p[dstOff + o * 2u] = srcList.t[b].p[cur[b] * 2u];
            d32.p[dstOff + o * 2u + 1u] = s32[b].p[cur[b] * 2u + 1u];
            ++cur[b];
        }
        dstOff += total * 2u;
        if (rep == 0u && sortedNum != nullptr) {
            for (uint32_t k = 0; k < 4u; ++k) { sortedNum[k] = cnt[k]; }
        }
    }
}
}
#endif  // FPGATE_LAND && !V2202_SUITE_SHIM_SORT_H

'''

# ------------------------------------------------------- B: RadiusTile4GX
FUNC = r'''
// ===== [v2595-c6gxw · 本包唯一机制变量] c6：一维 X 均匀桶 + 定长窗口 + `Sort32` 复原原始 j 序 =====
// 与父包 `RadiusTile4Scan` 的唯一区别 = **候选集**：父包每条查询把全部 n 个点在 UB 里跑一遍 d²
// （c6：n=1960 ⇒ 每查询 2x1960 lane，实测 186.670 us / 712 cycle-query）；本臂把「建桶」提到
// 核内一次，每查询只在 y 的 x 区间覆盖的 1~3 个桶（≈2 个桶）里算 d²（≈120 lane）。
//
// 为什么不是已封方向（`build/c6brk/REPORT.md` §5，AGENTS §0.5 第 5 条）：
//   已闭的只有「**块级** AABB 预筛 / **一维 F2 桶 v511** / **标量** qgrid v576」三种**具体实现**。
//   本臂是「全点 UB 驻留 + 桶边界按 8 lane 对齐（32 B）+ 窗口键排序复原原始 j」，
//   ① 不改候选**顺序**（排序键 = 原始 j，first-K 逐元素与父包同集同序）；
//   ② 走向量 `GatherMask` 压实，不是标量 qgrid；
//   ③ 不做块级盒跳过（c6 单批、点数 < 2048，本来就只有一块）。
// 契约：命中槽 = 原始 j 升序的前 kk 个；未命中槽 (-1,-1)；r<=0 或无候选 ⇒ 整行 (-1,-1)。
// 退路：任何一条门不成立 ⇒ `return false`，**此时一个字节都没写**，父包原样接管。
template <int DD, bool FP16, typename HT = half>
__aicore__ __attribute__((noinline)) bool RadiusTile4GX(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                     int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if constexpr (DD != 2) {
        return false;                                  // D=3 一格不碰（c1/c5/c7 原样走父包）
    } else {
        const int64_t n  = a.n;
        const int64_t kk = a.k;
        const int64_t nq = qs1 - qs0;
        const int64_t m  = a.m;
        const int64_t NB = (int64_t)GrdChunk<DD>::NB;  // 2048

        // ---------------- 门（与父包门 1~3 对齐，只收紧；任何一条不成立 ⇒ 未写一字节就回退）----------------
        if (FP16) { return false; }
        if (n < 256 || n > NB) { return false; }       // 全点一次驻留（本臂的前提）
        if (kk < 8 || kk > 32 || ((kk & 7) != 0)) { return false; }
        if (nq < 1) { return false; }
        if (a.seg || a.ignSame) { return false; }
        if (a.bx != 1 || a.by != 1) { return false; }
        if (a.head != 0 || a.n0 != 0) { return false; }
        if (!(a.r > 0.0f) || !(a.r2 > 0.0f) || !(a.r2 <= 3.4e38f)) { return false; }
        if (m <= 0 || m > 16777215) { return false; }
        const int64_t sbase = qs0 * kk;
        const int64_t nslot = nq * kk;
        if (!(a0 <= sbase && b0 >= sbase + nslot && a1 <= sbase && b1 >= sbase + nslot)) { return false; }
        if (((sbase * 8) & 31) != 0 || ((nslot * 8) & 31) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.o0) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.o1) & 31u) != 0) { return false; }

        int64_t qchunk = (int64_t)2048 / kk;
        if (qchunk > 32) { qchunk = 32; }
        if (qchunk < 4) { return false; }

        // ---------------- UB 布局（n <= 2048 时 <= 122 KB）----------------
        const uint32_t al   = (uint32_t)(((n + 63) / 64) * 64);        // <= 2048
        const uint32_t nwt  = 128u;                                    // 双交错掩码字数 = NB*2/32
        const uint32_t capL = (uint32_t)(n + 8 * 32 + 64);             // 桶数组容量（含 32 桶 8 lane 对齐空隙）
        const uint32_t WIN  = 256u;                                    // 窗口容量（lane）
        const uint32_t nrep = al / 64u;
        const uint32_t qcu  = (uint32_t)qchunk;
        const uint32_t kku  = (uint32_t)kk;

        uint32_t cur = 0u;
        const uint32_t oMKP  = cur; cur = ((cur + 2u * nwt * 4u + 63u) & ~63u);
        const uint32_t oXRW  = cur; cur = ((cur + al * 2u * 4u + 63u) & ~63u);
        const uint32_t oC0   = cur; cur = ((cur + al * 4u + 63u) & ~63u);
        const uint32_t oC1   = cur; cur = ((cur + al * 4u + 63u) & ~63u);
        const uint32_t oSCR  = cur; cur = ((cur + al * 4u + 63u) & ~63u);
        const uint32_t oGBI  = cur; cur = ((cur + al * 4u + 63u) & ~63u);
        const uint32_t oNEG  = cur; cur = ((cur + al * 4u + 63u) & ~63u);
        const uint32_t oJIT  = cur; cur = ((cur + al * 4u + 63u) & ~63u);
        const uint32_t oBX0  = cur; cur = ((cur + capL * 4u + 63u) & ~63u);
        const uint32_t oBX1  = cur; cur = ((cur + capL * 4u + 63u) & ~63u);
        const uint32_t oBXJ  = cur; cur = ((cur + capL * 4u + 63u) & ~63u);
        const uint32_t oBXN  = cur; cur = ((cur + capL * 4u + 63u) & ~63u);
        const uint32_t oRED  = cur; cur = ((cur + 256u * 4u + 63u) & ~63u);
        const uint32_t oRE2  = cur; cur = ((cur + 256u * 4u + 63u) & ~63u);
        const uint32_t oKH   = cur; cur = ((cur + WIN * 4u + 63u) & ~63u);
        const uint32_t oPJ   = cur; cur = ((cur + WIN * 4u + 63u) & ~63u);
        const uint32_t oD2   = cur; cur = ((cur + WIN * 4u + 63u) & ~63u);
        const uint32_t oTT   = cur; cur = ((cur + WIN * 4u + 63u) & ~63u);
        const uint32_t oPKA  = cur; cur = ((cur + 2u * WIN * 4u + 63u) & ~63u);
        const uint32_t oPKB  = cur; cur = ((cur + 2u * WIN * 4u + 63u) & ~63u);
        const uint32_t oWMK  = cur; cur = ((cur + 256u + 63u) & ~63u);
        const uint32_t oMKO  = cur; cur = ((cur + 32u + 63u) & ~63u);
        const uint32_t oYOF  = cur; cur = ((cur + 32u * 4u + 63u) & ~63u);
        const uint32_t oOFF  = cur; cur = ((cur + 36u * 4u + 63u) & ~63u);
        const uint32_t oYRAW = cur; cur = ((cur + 80u * 4u + 63u) & ~63u);
        const uint32_t oQY0  = cur; cur = ((cur + qcu * 4u + 63u) & ~63u);
        const uint32_t oQY1  = cur; cur = ((cur + qcu * 4u + 63u) & ~63u);
        const uint32_t oW0   = cur; cur = ((cur + qcu * kku * 8u + 63u) & ~63u);
        const uint32_t oW1   = cur; cur = ((cur + qcu * kku * 8u + 63u) & ~63u);
        const uint32_t oJRO  = cur; cur = ((cur + 32u * 4u + 63u) & ~63u);
        const uint32_t oIRO  = cur; cur = ((cur + 32u * 4u + 63u) & ~63u);
        if (cur > (188u * 1024u)) { return false; }                    // UB 兜底（真机 192 KB）

        LocalTensor<int32_t>  pm  (TPosition::VECCALC, oMKP, (uint32_t)(2u * nwt));
        LocalTensor<float>    xrw (TPosition::VECCALC, oXRW, (uint32_t)(al * 2u));
        LocalTensor<float>    c0  (TPosition::VECCALC, oC0, al);
        LocalTensor<float>    c1  (TPosition::VECCALC, oC1, al);
        LocalTensor<float>    scr (TPosition::VECCALC, oSCR, al);
        LocalTensor<int32_t>  gbi (TPosition::VECCALC, oGBI, al);
        LocalTensor<float>    neg (TPosition::VECCALC, oNEG, al);
        LocalTensor<int32_t>  jit (TPosition::VECCALC, oJIT, al);
        LocalTensor<float>    bx0 (TPosition::VECCALC, oBX0, capL);
        LocalTensor<float>    bx1 (TPosition::VECCALC, oBX1, capL);
        LocalTensor<int32_t>  bxj (TPosition::VECCALC, oBXJ, capL);
        LocalTensor<float>    bxn (TPosition::VECCALC, oBXN, capL);
        LocalTensor<float>    red (TPosition::VECCALC, oRED, 256u);
        LocalTensor<float>    re2 (TPosition::VECCALC, oRE2, 256u);
        LocalTensor<float>    kh  (TPosition::VECCALC, oKH, WIN);
        LocalTensor<int32_t>  pj  (TPosition::VECCALC, oPJ, WIN);
        LocalTensor<float>    d2  (TPosition::VECCALC, oD2, WIN);
        LocalTensor<float>    tt  (TPosition::VECCALC, oTT, WIN);
        LocalTensor<float>    pka (TPosition::VECCALC, oPKA, (uint32_t)(2u * WIN));
        LocalTensor<float>    pkb (TPosition::VECCALC, oPKB, (uint32_t)(2u * WIN));
        LocalTensor<uint8_t>  wmk (TPosition::VECCALC, oWMK, 256u);
        LocalTensor<uint32_t> mko (TPosition::VECCALC, oMKO, 8u);
        LocalTensor<uint32_t> yof (TPosition::VECCALC, oYOF, 32u);
        LocalTensor<int64_t>  yof64(TPosition::VECCALC, oYOF, 16u);
        LocalTensor<int32_t>  off (TPosition::VECCALC, oOFF, 36u);
        LocalTensor<float>    yraw(TPosition::VECCALC, oYRAW, 80u);
        LocalTensor<float>    qy0 (TPosition::VECCALC, oQY0, qcu);
        LocalTensor<float>    qy1 (TPosition::VECCALC, oQY1, qcu);
        LocalTensor<int32_t>  jro (TPosition::VECCALC, oJRO, 32u);
        LocalTensor<int32_t>  iro (TPosition::VECCALC, oIRO, 32u);

        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        GlobalTensor<float> gy;
        gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
        GlobalTensor<int64_t> gw0;
        GlobalTensor<int64_t> gw1;
        gw0.SetGlobalBuffer(a.o0);
        gw1.SetGlobalBuffer(a.o1);

        // ================= 阶段 0：读点 + 解交错（每核一次，与查询数无关） =================
        {
            const uint32_t nf8 = (uint32_t)(((n * 2) + 7) & ~((int64_t)7));
            DataCopy(xrw, gx[0], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            RadiusBuildDeintMask<DD>(pm, nwt);
            LocalTensor<int32_t> rawI = xrw.template ReinterpretCast<int32_t>();
            uint64_t rsv = 0ull;
            GatherMask(c0.template ReinterpretCast<int32_t>(), rawI,
                       pm.template ReinterpretCast<uint32_t>(), true, (uint32_t)(n * 2), {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
            GatherMask(c1.template ReinterpretCast<int32_t>(), rawI,
                       pm[nwt].template ReinterpretCast<uint32_t>(), true, (uint32_t)(n * 2), {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
        }

        // ================= 阶段 1：xmin / xmax（WholeReduceMax，本仓实证形态）×2 =================
        if (al > (uint32_t)n) {
            Duplicate(c0[(uint32_t)n], c0.GetValue(0u), (uint32_t)(al - (uint32_t)n));   // 补齐不清零：保持 min/max 不变
            PipeBarrier<PIPE_V>();
        }
        Muls(scr, c0, -1.0f, al);
        PipeBarrier<PIPE_V>();
        WholeReduceMax(red, c0, uint64_t(64), (uint8_t)nrep, 1, 1, 8);
        WholeReduceMax(re2, scr, uint64_t(64), (uint8_t)nrep, 1, 1, 8);
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        float xmax = red.GetValue(0u);
        float nmin = re2.GetValue(0u);
        for (uint32_t r = 1u; r < nrep; ++r) {
            const float v = red.GetValue(r * 8u);
            if (v > xmax) { xmax = v; }
            const float w = re2.GetValue(r * 8u);
            if (w > nmin) { nmin = w; }
        }
        const float xmin = -nmin;
        const float span = xmax - xmin;
        if (!(span > 0.0f) || !(span < 3.0e38f)) { return false; }
        const float invh = 32.0f / span;                       // 32 桶，桶宽 h = span/32

        // ================= 阶段 2：桶坐标 t=(x-xmin)/h ∈ [0,32)，再 floor 分桶（精确划分） =================
        Adds(scr, c0, -xmin, al);
        PipeBarrier<PIPE_V>();
        Muls(scr, scr, invh, al);
        PipeBarrier<PIPE_V>();
        Maxs(scr, scr, 0.0f, al);                              // floor 与 trunc 对齐（负数归 0）
        PipeBarrier<PIPE_V>();
        Mins(scr, scr, 31.999f, al);                           // xmax 落 31 号桶（不能出 32）
        PipeBarrier<PIPE_V>();
        Cast(gbi, scr, RoundMode::CAST_FLOOR, (int32_t)al);
        PipeBarrier<PIPE_V>();
        if (al > (uint32_t)n) {
            Duplicate(gbi[(uint32_t)n], (int32_t)-1, (uint32_t)(al - (uint32_t)n));  // 空位永不被选中
            PipeBarrier<PIPE_V>();
        }

        // -j（排序键，float）与 j（载荷，int32）两张表：8 个标量种子 + 倍长（不用 CreateVecIndex / int<->float Cast）
        for (uint32_t j = 0u; j < 8u; ++j) {
            neg.SetValue(j, -(float)(int32_t)j);
            jit.SetValue(j, (int32_t)j);
        }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t spn = 8u; spn < al; spn <<= 1u) {
            const uint32_t nb2 = ((al - spn) < spn) ? (al - spn) : spn;
            Adds(neg[spn], neg, -(float)(int32_t)spn, nb2);
            Adds(jit[spn], jit, (int32_t)spn, nb2);
            PipeBarrier<PIPE_V>();
        }

        // ================= 阶段 3：建桶（每桶 1 次掩码 + 4 次压实；目标起点 8 lane 对齐 = 32 B） =================
        Duplicate(bx0, GRID_FAR, capL);
        Duplicate(bx1, GRID_FAR, capL);
        Duplicate(bxj, (int32_t)-1, capL);
        Duplicate(bxn, -3.0e38f, capL);                        // 空位键必须最负 ⇒ 排序时永远排最后
        PipeBarrier<PIPE_V>();
        int32_t wr = 0;
        int32_t maxLen = 0;
        for (int32_t b = 0; b < 32; ++b) {
            off.SetValue((uint32_t)b, wr);
            CompareScalar(wmk, gbi, (int32_t)b, CMPMODE::EQ, (int32_t)n);
            PipeBarrier<PIPE_V>();
            uint64_t rsv = 0ull;
            GatherMask(bx0[wr].template ReinterpretCast<int32_t>(), c0.template ReinterpretCast<int32_t>(),
                       wmk.template ReinterpretCast<uint32_t>(), true, (uint32_t)n, {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
            GatherMask(bx1[wr].template ReinterpretCast<int32_t>(), c1.template ReinterpretCast<int32_t>(),
                       wmk.template ReinterpretCast<uint32_t>(), true, (uint32_t)n, {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
            GatherMask(bxj[wr], jit, wmk.template ReinterpretCast<uint32_t>(), true, (uint32_t)n,
                       {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
            GatherMask(bxn[wr].template ReinterpretCast<int32_t>(), neg.template ReinterpretCast<int32_t>(),
                       wmk.template ReinterpretCast<uint32_t>(), true, (uint32_t)n, {1, 1, 0, 0}, rsv);
            PipeBarrier<PIPE_V>();
            const int32_t len = (int32_t)rsv;
            if (len > maxLen) { maxLen = len; }
            wr = (wr + len + 7) & ~7;
        }
        off.SetValue(32u, wr);
        if (wr > (int32_t)capL) { return false; }              // 理论不可达（capL 已含 32*8 余量）

        // 窗口跨桶数 DLB = trunc(2r/h + 1) >= ceil(2r/h)，再 +0（trunc 已含 1 桶余量）
        const float dlbf = (2.0f * a.r) * invh + 1.0f;
        if (!(dlbf >= 1.0f) || !(dlbf < 1.0e6f)) { return false; }
        int32_t DLB = (int32_t)dlbf;
        if (DLB < 1) { DLB = 1; }
        if (DLB > 30) { return false; }                        // 窗口太长 ⇒ 回退父包
        if ((int64_t)(DLB + 1) * (int64_t)maxLen > (int64_t)WIN) { return false; }   // 窗口溢出 ⇒ 回退父包

        // y 去交错偏移表（y0/y1 各一次 `Gather`，srcBase 带 sh 位移）：off[i] = i*8 字节
        for (uint32_t j = 0u; j < 32u; j += 2u) {
            const uint64_t lo = (uint64_t)(j * 8u);
            const uint64_t hi = (uint64_t)((j + 1u) * 8u);
            yof64.SetValue(j >> 1u, (int64_t)((hi << 32) | lo));
        }
        mko.SetValue(0u, 0xAAAAAAAAu);                         // 64 lane 里的奇数位 = 8 B 对的载荷位
        mko.SetValue(1u, 0xAAAAAAAAu);
        PipeBarrier<PIPE_ALL>();

#ifdef V2595_GX_PROBE
        ++g_v2595_build;
        g_v2595_maxlen += (long long)maxLen;
        g_v2595_dlb += (long long)DLB;
#endif

        // ================= 阶段 4：逐段查询 =================
        const int64_t WSLOT = 2048;
        for (int64_t qoff = 0; qoff < nq; qoff += qchunk) {
            const int64_t cnq    = ((nq - qoff) < qchunk) ? (nq - qoff) : qchunk;
            const int64_t cqs0   = qs0 + qoff;
            const int64_t csbase = cqs0 * kk;
            const int64_t cnslot = cnq * kk;
            {   // 段内空槽预填 (-1,-1)：int64 的 -1 = 两个 int32 的 -1（`Duplicate<int64_t>` 不支持）
                LocalTensor<int32_t> w0i(TPosition::VECCALC, oW0, (uint32_t)(cnslot * 2));
                LocalTensor<int32_t> w1i(TPosition::VECCALC, oW1, (uint32_t)(cnslot * 2));
                Duplicate(w0i, (int32_t)-1, (uint32_t)(cnslot * 2));
                Duplicate(w1i, (int32_t)-1, (uint32_t)(cnslot * 2));
                PipeBarrier<PIPE_V>();
            }
            {   // y 段：一次 32 B 对齐 DMA + 两次 Gather 取 y0/y1（父包是每查询 2 次 GM 标量读 ≈146 cycle）
                const int64_t base4 = cqs0 & ~(int64_t)3;
                const int64_t sh4   = cqs0 - base4;
                int64_t nrd = (sh4 + cnq + 3) & ~(int64_t)3;
                const int64_t avail = ((m - base4) / 4) * 4;
                if (nrd > avail) { nrd = avail; }
                if (nrd >= sh4 + cnq) {
                    DataCopy(yraw, gy[base4 * 2], (uint32_t)(nrd * 2));
                    SetFlag<HardEvent::MTE2_V>(0);
                    WaitFlag<HardEvent::MTE2_V>(0);
                    Gather(qy0, yraw, yof, (uint32_t)(sh4 * 8), (uint32_t)cnq);
                    PipeBarrier<PIPE_V>();
                    Gather(qy1, yraw, yof, (uint32_t)(sh4 * 8 + 4), (uint32_t)cnq);
                    PipeBarrier<PIPE_V>();
                    SetFlag<HardEvent::V_S>(0);
                    WaitFlag<HardEvent::V_S>(0);
                } else {   // 尾段兜底：逐查询标量 GM 读（语义不变，只在末段 ≤3 条查询上发生）
                    for (int64_t q = 0; q < cnq; ++q) {
                        __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (cqs0 + q) * 2;
                        qy0.SetValue((uint32_t)q, yf[0]);
                        qy1.SetValue((uint32_t)q, yf[1]);
                    }
                    PipeBarrier<PIPE_ALL>();
                }
            }
            for (int64_t q = 0; q < cnq; ++q) {
                const int64_t qi = cqs0 + q;
                const float yv0 = qy0.GetValue((uint32_t)q);
                const float yv1 = qy1.GetValue((uint32_t)q);
                float tq = (yv0 - a.r - xmin) * invh;          // 查询 x 区间下界所在桶
                int32_t bq = 0;
                if (tq > 0.0f) { bq = (int32_t)tq; }
                if (bq > 31) { bq = 31; }
                int32_t be = bq + DLB;
                if (be > 32) { be = 32; }
                const int32_t ws = off.GetValue((uint32_t)bq);
                const int32_t we = off.GetValue((uint32_t)be);
                if (we <= ws) { continue; }                    // 该带内无候选 ⇒ 整行保持预填 (-1,-1)
                const uint32_t wu = (uint32_t)(we - ws);       // 已 8 lane 对齐（off 全 8 对齐）
                float nys[2];
                nys[0] = -yv0;
                nys[1] = -yv1;
                // d² 链：与 `RadiusTile4Scan` 逐 op 同形（Adds/Mul/Mul/Add/CompareScalar，含同样屏障）
                RadiusChainBatch<float>(d2, tt, bx0[ws], bx1[ws], nys, nys + 1, 1, wu, wu, a.r2, wmk);
                // 压实命中：键 = -j（升序 j => 降序键），载荷 = j
                Duplicate(kh, -3.0e38f, WIN);
                Duplicate(pj, (int32_t)-1, WIN);
                PipeBarrier<PIPE_V>();
                uint64_t nh = 0ull;
                GatherMask(kh.template ReinterpretCast<int32_t>(), bxn[ws].template ReinterpretCast<int32_t>(),
                           wmk.template ReinterpretCast<uint32_t>(), true, wu, {1, 1, 0, 0}, nh);
                PipeBarrier<PIPE_V>();
                GatherMask(pj, bxj[ws], wmk.template ReinterpretCast<uint32_t>(), true, wu, {1, 1, 0, 0}, nh);
                PipeBarrier<PIPE_V>();
                SetFlag<HardEvent::V_S>(0);
                WaitFlag<HardEvent::V_S>(0);
                if ((int32_t)nh > 32) {                        // 慢路（命中 > 32）：8 段 Sort32 + 三级 MrgSort
                    Sort32(pka, kh, pj.template ReinterpretCast<uint32_t>(), 8);
                    PipeBarrier<PIPE_V>();
                    const uint16_t cnt1[4] = {32u, 32u, 32u, 32u};
                    uint32_t snum[4];
                    {
                        MrgSortSrcList<float> s1(pka[0], pka[64], pka[128], pka[192]);
                        MrgSort<float, false>(pkb, s1, cnt1, snum, 15u, 1);
                    }
                    PipeBarrier<PIPE_V>();
                    {
                        MrgSortSrcList<float> s2(pka[256], pka[320], pka[384], pka[448]);
                        MrgSort<float, false>(pkb[256], s2, cnt1, snum, 15u, 1);
                    }
                    PipeBarrier<PIPE_V>();
                    const uint16_t cnt2[4] = {128u, 128u, 0u, 0u};
                    {
                        MrgSortSrcList<float> s3(pkb[0], pkb[256], pkb[0], pkb[0]);
                        MrgSort<float, false>(pka, s3, cnt2, snum, 3u, 1);
                    }
                    PipeBarrier<PIPE_V>();
#ifdef V2595_GX_PROBE
                    ++g_v2595_big;
#endif
                } else {                                       // 快路（>=90% 查询）：一次 Sort32
                    Sort32(pka, kh, pj.template ReinterpretCast<uint32_t>(), 1);
                    PipeBarrier<PIPE_V>();
                }
                uint64_t rv = 0ull;                            // 取出 32 对的载荷（奇数 lane = j）
                GatherMask(jro, pka.template ReinterpretCast<int32_t>(), mko, true, 64u, {1, 1, 0, 0}, rv);
                PipeBarrier<PIPE_V>();
                Duplicate(iro, (int32_t)qi, kku);              // i 列：命中槽 = qi，其余 -1
                if ((int32_t)nh < (int32_t)kku) {
                    Duplicate(iro[(uint32_t)nh], (int32_t)-1, (uint32_t)(kku - (uint32_t)nh));
                }
                PipeBarrier<PIPE_V>();
                LocalTensor<int64_t> sjr(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(q * kk) * 8u), kku);
                LocalTensor<int64_t> sir(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(q * kk) * 8u), kku);
                Cast(sjr, jro, RoundMode::CAST_NONE, (int32_t)kku);
                PipeBarrier<PIPE_V>();
                Cast(sir, iro, RoundMode::CAST_NONE, (int32_t)kku);
                PipeBarrier<PIPE_V>();
#ifdef V2595_GX_PROBE
                ++g_v2595_q;
                if (nh > 0ull) { ++g_v2595_hitq; }
                if (nh > (uint64_t)kk) { g_v2595_ovf += (long long)(nh - (uint64_t)kk); }
#endif
            }
            // ---- 落盘（照父包 `DataCopyPad(blockCount=1)` 形态）----
            {
                SetFlag<HardEvent::S_MTE3>(0);
                WaitFlag<HardEvent::S_MTE3>(0);
                for (int64_t f = 0; f < cnslot; f += WSLOT) {
                    const int64_t rem = cnslot - f;
                    const int64_t len = (rem < WSLOT) ? rem : WSLOT;
                    DataCopyExtParams cp;
                    cp.blockCount = (uint16_t)1u;
                    cp.blockLen   = (uint32_t)(len * 8);
                    cp.srcStride  = 0u;
                    cp.dstStride  = 0u;
                    cp.rsv        = 0u;
                    LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(f * 8)), (uint32_t)len);
                    LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(f * 8)), (uint32_t)len);
                    DataCopyPad(gw0[csbase + f], v0, cp);
                    DataCopyPad(gw1[csbase + f], v1, cp);
                }
                SetFlag<HardEvent::MTE3_S>(0);
                WaitFlag<HardEvent::MTE3_S>(0);
                PipeBarrier<PIPE_ALL>();
            }
        }

#ifdef V2595_GX_PROBE
        ++g_v2595_calls;
#endif
        return true;                                       // [v2595] 路由到此 = 本臂全权负责（含"无命中"）
    }
}

'''

PROBE_DECL = r'''#ifdef V2595_GX_PROBE
static long long g_v2595_calls   = 0;   // 本臂成功接管次数（每核一次）
static long long g_v2595_build   = 0;   // 建桶次数
static long long g_v2595_q       = 0;   // 处理过的查询数
static long long g_v2595_hitq    = 0;   // 至少 1 个命中的查询数
static long long g_v2595_big     = 0;   // 走慢路（命中 > 32）的查询数
static long long g_v2595_ovf     = 0;   // 命中数超过 kk 的总溢出量（应为 0 才能证明截断正确）
static long long g_v2595_maxlen  = 0;   // 各核 maxLen 之和（诊断）
static long long g_v2595_dlb     = 0;   // 各核 DLB 之和（诊断）
#endif

'''

ANCHOR_SHIM = 'template <int DD, bool FP16, typename HT = half>\n__aicore__ __attribute__((noinline)) bool RadiusTile4Scan('
ANCHOR_CALL = '                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
NEW_CALL = ('                if (RadiusTile4GX<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n' + ANCHOR_CALL)


def main():
    with io.open(K, 'r', encoding='utf-8', newline='') as f:
        src = f.read()
    if 'RadiusTile4GX' in src:
        print('ALREADY-PATCHED: 拒绝重复插入')
        return 1
    if ANCHOR_SHIM not in src:
        print('ANCHOR-MISSING: RadiusTile4Scan 定义锚点没找到')
        return 2
    if src.count(ANCHOR_CALL) != 1:
        print('ANCHOR-CALL: 调用点出现 %d 次（要求 1）' % src.count(ANCHOR_CALL))
        return 3
    # A + B 一起插在 `RadiusTile4Scan` 定义之前
    src = src.replace(ANCHOR_SHIM, PROBE_DECL + SHIM + FUNC + ANCHOR_SHIM, 1)
    # C 调用点
    src = src.replace(ANCHOR_CALL, NEW_CALL, 1)
    if '\r\n' in src:
        print('CRLF-LEAK: 源里本来就有 CRLF！')
        return 4
    with io.open(K, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    orig = len(src) - len(PROBE_DECL) - len(SHIM) - len(FUNC) - (len(NEW_CALL) - len(ANCHOR_CALL))
    print('OK: +%d B (probe %d, shim %d, func %d, call %d)'
          % (len(src) - orig, len(PROBE_DECL), len(SHIM), len(FUNC), len(NEW_CALL) - len(ANCHOR_CALL)))
    print('file = %d B, lines = %d, CRLF = 0' % (len(src.encode('utf-8')), src.count('\n') + 1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
