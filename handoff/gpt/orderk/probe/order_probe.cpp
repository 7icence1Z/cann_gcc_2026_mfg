// =====================================================================
// [orderk/probe] "从 ~600 个候选下标里取出 j 最小的 64 个（升序）"
//                —— 最小语义 TU + **计价器**（host 侧，不是真机证据）
// ---------------------------------------------------------------------
// 做两件事：
//   ① 语义：只用**已被真机证明可用**的原语（CompareScalar / GatherMask / DataCopy /
//      SetValue / GetValue）把"64 选 + 升序"做出来，与"朴素排序"逐元素对拍。
//   ② 计价：每一步的**调用次数**直接从 shim 计数器抠（g_n_vec / g_n_get / g_n_set），
//      再按两个 tariff 折 cyc/查询 ⇒ 设计文档的 cyc 账是**数出来的**，不是估出来的。
//
// ⚠️ 不是真机证据（AGENTS：自写 shim / 双门全绿都不能证真机可用）。
// ⚠️ 真机形态限制（第 146 炮换来，shim 会 static_assert 拒）：
//      GatherMask 的落点/源张量只能是 int32_t；CompareScalar 的源只能是 fp32。
//      ⇒ 本 TU 的核心构造：**只有一份缓冲**，ReinterpretCast 拿两个视图 ——
//        fp32 视图（值 = j，给 CompareScalar）/ int32 视图（位模式，给 GatherMask）。
//        压实只搬 32 bit 位模式、与类型无关 ⇒ **不需要双份**，也不需要 int↔float 转换
//        （那个 Cast 原语根本不存在，只有 fp16↔fp32 的）。
// 编译：g++ -O2 -std=c++17 order_probe.cpp -o order_probe.exe -I ../../../../build/research/2dtile
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <random>
#include <limits>
#include <algorithm>

#define __aicore__
#define __gm__
#include "shim2dt.h"

using namespace AscendC;

// ---------------- 形状（c4 真形状）----------------
// n = m ≈ 26 000，单位正方形均匀，r ≈ 0.0758（盘内 ≈ 470 点）
// 16×16 格（s = 0.0625），查询命中 3×3 = 9 格 ⇒ 候选 ≈ 9×101 ≈ 913；盘内命中 ≈ 470 (= 真 c4)
enum { N_PTS = 26000, K_OUT = 64, GRID = 16, MAXM = 1024 };

// ---------------- UB 布局（字节偏移，32 B 对齐；总量 < 20 KB）----------------
static const uint32_t OFF_CAND  = 0;      // float[1024] 候选 j（值 = j；乱序 = 按格号）
static const uint32_t OFF_LIVE  = 4096;   // float[1024] 活集（二分收缩用）
static const uint32_t OFF_KEEP  = 8192;   // float[1024] 压实落点
static const uint32_t OFF_MASK  = 12288;  // uint8[128] 位压缩掩码
static const uint32_t OFF_BMAP  = 12416;  // int32[408] n 位位图（26 000 bit = 3.25 KB）
static const uint32_t OFF_OUT32 = 14080;  // int32[64] 升序输出
static const uint32_t OFF_ACC   = 14336;  // float[1024] "已确属答案"的累加区
static const uint32_t OFF_ZERO  = 18432;  // int32[408]  常零缓冲（位图 DMA 清零）

static const GatherMaskParams GM = {1, 1, 0, 0};

static LocalTensor<float>   TF(uint32_t off, uint32_t n) { return LocalTensor<float>(TPosition::VECCALC, off, n); }
static LocalTensor<int32_t> TI(uint32_t off, uint32_t n) { return TF(off, n).ReinterpretCast<int32_t>(); }
static LocalTensor<uint8_t> TU8(uint32_t off) { return LocalTensor<uint8_t>(TPosition::VECCALC, off, 128); }
static unsigned char *UB(uint32_t off) { return g_vec_ub + off; }

struct Price { long vec, get, set; };
static Price Snap() { return Price{(long)g_n_vec, (long)g_n_get, (long)g_n_set}; }
static Price Sub(Price a, Price b) { return Price{a.vec - b.vec, a.get - b.get, a.set - b.set}; }

// ============ Split：一次过"数 + 同序压实"============
// 返回 cntLow = #{live[i] < T}；GatherMask 回吐的 rsvdCnt 就是**免费计数**。
// keepLow=true  → live[i] <  T 同序压进 KEEP
// keepLow=false → live[i] >= T 同序压进 KEEP（NOT 不可用 ⇒ 靠第二次 CompareScalar 造反掩码）
// 每 64 lane chunk 的价：CompareScalar ×1 + GatherMask ×1 = **2 op**
static uint32_t Split(uint32_t m, float T, bool keepLow) {
    uint32_t cntLow = 0, got = 0;
    const uint32_t chunks = (m + 63u) / 64u;
    for (uint32_t c = 0; c < chunks; ++c) {                       // 低半边（顺便计数）
        const uint32_t base = c * 64u;
        const uint32_t cal = (m - base >= 64u) ? 64u : (m - base);
        uint64_t selv = 0;
        CompareScalar(TU8(OFF_MASK), TF(OFF_LIVE + base * 4u, cal), T, CMPMODE::LT, cal);
        GatherMask(TI(OFF_KEEP + got * 4u, 64), TI(OFF_LIVE + base * 4u, 64),
                   TU8(OFF_MASK).ReinterpretCast<uint32_t>(), true, cal, GM, selv);
        cntLow += (uint32_t)selv;
        got += (uint32_t)selv;
    }
    if (keepLow) { return cntLow; }
    got = 0;                                                      // 高半边
    for (uint32_t c = 0; c < chunks; ++c) {
        const uint32_t base = c * 64u;
        const uint32_t cal = (m - base >= 64u) ? 64u : (m - base);
        uint64_t selv = 0;
        CompareScalar(TU8(OFF_MASK), TF(OFF_LIVE + base * 4u, cal), T, CMPMODE::GE, cal);
        GatherMask(TI(OFF_KEEP + got * 4u, 64), TI(OFF_LIVE + base * 4u, 64),
                   TU8(OFF_MASK).ReinterpretCast<uint32_t>(), true, cal, GM, selv);
        got += (uint32_t)selv;
    }
    return cntLow;
}

// ============ 步骤 2：二分出"第 64 小的值"（活集每轮按 2 的幂收缩）============
// 不变式：#{j < lo} < K_OUT <= #{j < hi}；j 互不相同 ⇒ 终值 hi = j_(64)+1
// 被丢掉的"低半边"整批都属于答案（都 < 终阈值）⇒ 累加进 ACC，不能扔
static float SelectKth(uint32_t &m, uint32_t &a) {
    uint32_t lo = 0, hi = N_PTS;
    a = 0;
    while (hi - lo > 1u && m > 0u) {
        const float T = (float)(lo + (hi - lo) / 2u);
        const uint32_t cntLow = Split(m, T, true);      // 低半边已同序压进 KEEP
        const uint32_t need = K_OUT - a;               // ★相对目标：活集里还需凑多少个
        uint32_t keep;
        if (cntLow >= need) { hi = (uint32_t)T; keep = cntLow; }
        else {
            memcpy(UB(OFF_ACC + a * 4u), UB(OFF_KEEP), cntLow * 4u);   // 低半边整批入答案
            a += cntLow;
            lo = (uint32_t)T;
            Split(m, T, false);                          // 高半边 → KEEP
            keep = m - cntLow;
        }
        memcpy(UB(OFF_LIVE), UB(OFF_KEEP), keep * 4u);
        m = keep;
#ifdef DBG
        printf("  [dbg] lo=%u hi=%u m=%u a=%u cntLow=%u\n", lo, hi, m, a, cntLow);
#endif
    }
    return (float)hi;
}

// ============ 步骤 3：升序发射（**唯一能升序的表示 = 位图**）============
static uint32_t EmitSorted(uint32_t m, uint32_t a) {
    // 位图清零：1 个向量 op（fp32 Mul 是**已被真机证明 rc=0** 的原语；all-zero 位模式跨域同义）
    Mul(TF(OFF_BMAP, 408), TF(OFF_ZERO, 408), TF(OFF_ZERO, 408), 408);
    memcpy(UB(OFF_LIVE + m * 4u), UB(OFF_ACC), a * 4u);         // ACC ∪ LIVE 拼成一段
    const uint32_t n = m + a;
    for (uint32_t i = 0; i < n; ++i) {                          // ★标量散射：每候选 3 次标量访存
        const uint32_t j = (uint32_t)TF(OFF_LIVE, n).GetValue(i);
        const uint32_t w = j >> 5u, b = j & 31u;
        const int32_t old = TI(OFF_BMAP, 408).GetValue(w);
        TI(OFF_BMAP, 408).SetValue(w, old | (int32_t)(1u << b));
    }
    uint32_t out = 0, w = 0;
    while (out < K_OUT && w < 408u) {                           // ★升序天然成立
        int32_t word = TI(OFF_BMAP, 408).GetValue(w);
        while (word != 0 && out < K_OUT) {
            const uint32_t b = (uint32_t)__builtin_ctz((uint32_t)word);
            TI(OFF_OUT32, K_OUT).SetValue(out++, (int32_t)((w << 5u) + b));
            word &= word - 1;
        }
        ++w;
    }
    return out;
}

int main() {
    // ---------- 造数据：单位正方形均匀点云 + 3×3 格候选（每格内部 j 升序 = 选项 B）----------
    std::mt19937 rng(20261121u);
    std::uniform_real_distribution<float> U(0.0f, 1.0f);
    std::vector<float> px(N_PTS), py(N_PTS);
    for (int i = 0; i < N_PTS; ++i) { px[i] = U(rng); py[i] = U(rng); }

    const float s = 1.0f / GRID;
    int q = 0;
    while (q < N_PTS && ((int)(px[q] * GRID) <= 0 || (int)(px[q] * GRID) >= GRID - 1 ||
                         (int)(py[q] * GRID) <= 0 || (int)(py[q] * GRID) >= GRID - 1)) { ++q; }
    const int cx = (int)(px[q] * GRID), cy = (int)(py[q] * GRID);
    // 查询点放到本格中心 ⇒ 半径 0.07 的盘完全落在 3×3 格内 ⇒ 候选集与真解一致
    const float qx = (cx + 0.5f) * s, qy = (cy + 0.5f) * s;
    const float r = 0.0758f, r2 = r * r;   // 真 c4 的 r

    // ★入题口径：排序步骤看到的候选表 = **距离已判过的命中表**（~470 个），
    //   顺序 = 按格号（9 段，每段内部 j 升序 = 选项 B）。~913 是"过距离之前"的候选数。
    std::vector<int32_t> cand;
    int32_t preDist = 0;
    for (int gy = cy - 1; gy <= cy + 1; ++gy)
        for (int gx = cx - 1; gx <= cx + 1; ++gx)
            for (int j = 0; j < N_PTS; ++j) {      // 这一遍 j 升序 ⇒ 每格内部天然升序（选项 B）
                if ((int)(px[j] * GRID) != gx || (int)(py[j] * GRID) != gy) { continue; }
                ++preDist;
                const float dx = qx - px[j], dy = qy - py[j];
                if (dx * dx + dy * dy <= r2) { cand.push_back((int32_t)j); }
            }
    std::vector<int32_t> &hits = cand;
    std::vector<int32_t> ref(hits);
    std::sort(ref.begin(), ref.end());
    if ((int)ref.size() > K_OUT) { ref.resize(K_OUT); }

    // ---------- 灌进 UB：一份缓冲，值 = j（float）----------
    const uint32_t M = (uint32_t)cand.size();
    for (uint32_t i = 0; i < M; ++i) { TF(OFF_CAND, MAXM).SetValue(i, (float)cand[i]); }
    memcpy(UB(OFF_LIVE), UB(OFF_CAND), MAXM * 4u);

    // ---------- 跑 ----------
    Price p0 = Snap();
    uint32_t m = M, a = 0;
    const float T = SelectKth(m, a);               // 之后 ACC∪LIVE = 恰好 64 个"最小的 j"，仍乱序
    Price p1 = Snap();
    const uint32_t nOut = EmitSorted(m, a);
    Price p2 = Snap();

    // ---------- 对拍 ----------
    std::vector<int32_t> got;
    for (uint32_t i = 0; i < m + a; ++i) { got.push_back((int32_t)TF(OFF_LIVE, m + a).GetValue(i)); }
    std::vector<int32_t> gotSet(got);
    std::sort(gotSet.begin(), gotSet.end());
    if ((int)gotSet.size() > K_OUT) { gotSet.resize(K_OUT); }
    const bool setOk = (gotSet == ref);
    bool sortOk = (nOut == (uint32_t)ref.size());
    for (uint32_t i = 0; sortOk && i < nOut; ++i) {
        sortOk = (TI(OFF_OUT32, K_OUT).GetValue(i) == ref[i]);
    }

    printf("shape        : n=%d grid=%dx%d s=%.4f r=%.4f (c4-like)\n", N_PTS, GRID, GRID, s, r);
    printf("pre-dist cand = %d   hit list M = %u   K = %d   answer = %u\n",
           preDist, M, K_OUT, (unsigned)ref.size());
    printf("T (=kth+1)   = %.0f   acc + live = %u + %u = %u   emitted = %u\n", T, a, m, a + m, nOut);
    printf("SEMANTIC     : set=%s  sorted=%s\n", setOk ? "OK" : "FAIL", sortOk ? "OK" : "FAIL");

    // ---------- 计价 ----------
    Price sel = Sub(p1, p0), emi = Sub(p2, p1), tot = Sub(p2, p0);
    printf("\n-- op ledger (shim counters, 1 query) ---------------------------\n");
    printf("stage2 select: vecOps=%ld  Get=%ld  Set=%ld\n", sel.vec, sel.get, sel.set);
    printf("stage3 emit  : vecOps=%ld  Get=%ld  Set=%ld\n", emi.vec, emi.get, emi.set);
    printf("TOTAL        : vecOps=%ld  Get=%ld  Set=%ld\n", tot.vec, tot.get, tot.set);

    const double SC = 8.7;   // 标量 Get/SetValue 单价（AGENTS 实测 4.85 ns ≈ 8.7-9.4 cyc）
    const double v = (double)tot.vec, sc = (double)(tot.get + tot.set);
    const double A = v * 2.2 + sc * SC;    // tariff A: UB 有效带宽 232 B/cyc ⇒ 64-lane 二元 op ≈ 2.2 cyc
    const double B = v * 10.0 + sc * SC;   // tariff B: 0.156 cyc/元素 roofline ⇒ 64-lane op ≈ 10 cyc（按此判决）
    printf("\n-- cyc/query ---------------------------------------------------\n");
    printf("tariff A (2.2 cyc/vecOp): %6.0f vec + %5.0f scalar = %6.0f cyc\n", v * 2.2, sc * SC, A);
    printf("tariff B (10  cyc/vecOp): %6.0f vec + %5.0f scalar = %6.0f cyc\n", v * 10.0, sc * SC, B);
    printf("budget 150 cyc/query    => A x%.1f over, B x%.1f over\n", A / 150.0, B / 150.0);
    printf("wall: 64 outs x 1 scalar touch x %.1f = %.0f cyc (>150, 与算法无关)\n", SC, 64 * SC);
    printf("VERDICT: %s\n", (A <= 150.0) ? "可做" : "不可做");
    return (setOk && sortOk) ? 0 : 1;
}
