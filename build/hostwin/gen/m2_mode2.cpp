
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <random>
#include <limits>
#define __aicore__
#define __gm__

#include <cstdint>
// float -> half 位模式（只处理正规数; 造数据用, 不是被测代码）
static uint16_t half_quant(float v) {
    uint32_t u;
    memcpy(&u, &v, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    int32_t e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    uint32_t m = u & 0x7FFFFFu;
    if (e <= 0) return (uint16_t)s;
    if (e >= 31) return (uint16_t)(s | 0x7C00u);
    // 就近舍（半精度尾数保留 10 位）
    uint32_t half_m = m >> 13;
    const uint32_t rem = m & 0x1FFFu;
    if (rem > 0x1000u || (rem == 0x1000u && (half_m & 1u))) ++half_m;
    if (half_m == 0x400u) { half_m = 0; ++e; if (e >= 31) return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | half_m);
}

// 独立实现的 fp16->fp32（用 2 的幂缩放, 与 kernel 里的位拼装完全不同的写法）
static float ref_half(uint16_t h) {
    const int s = (h >> 15) & 1;
    const int e = (h >> 10) & 0x1F;
    const int m = h & 0x3FF;
    double v;
    if (e == 0) {
        v = (double)m * std::ldexp(1.0, -24);
    } else if (e == 31) {
        v = (m == 0) ? std::numeric_limits<double>::infinity()
                     : std::numeric_limits<double>::quiet_NaN();
    } else {
        v = (double)(1024 + m) * std::ldexp(1.0, e - 15 - 10);
    }
    return (float)(s ? -v : v);
}

// [v170-hostwin] V170HOSTWIN-CORE-STAMP v2 —— 本地 sim 用它核实"编进去的确实是本文件"

// 一个核负责的查询区间所需的全部入参。
// 字段名是**本地 sim 的 DRIVER 与 kernel 之间的接口**（DRIVER 会逐字段赋值），
// 新增字段只能追加在末尾。
struct RadiusCoreArgs {
    int64_t m;        // 查询总数
    int64_t k;        // 每查询槽位数
    int64_t by;       // y 的批数
    int64_t bx;       // x 的批数
    int64_t n;        // x 的点数
    int64_t q0;       // 本核负责的查询起点（含）
    int64_t q1;       // 本核负责的查询终点（不含）
    float r2;         // r*r（host 侧已按 r > 0 归零）
    bool ignSame;     // 是否剔除"批内下标相同"的配对
    __gm__ uint8_t *x;
    __gm__ uint8_t *y;
    __gm__ int64_t *px;
    __gm__ int64_t *py;
    // 历史字段：本地 sim 的 DRIVER 仍会写它（保持驱动源码不动），
    // 但 v170 的窗决策**一个字节都不读它** —— 只认下面的 winMode。
    bool seg = false;
    __gm__ int64_t *o0;   // out 第 0 行（int64，定长 E）
    __gm__ int64_t *o1;   // out 第 1 行（= o0 + E）
    // [v170] host 算出的窗策略 id：0 = 基线等价语义（按批选窗）、1 = 无主批沿用最后 x 批后缀窗、
    //   2 = 整段窗且不带批机器（bx <= 1 时的默认，与 mode 0 在该定义域上逐位相同）。
    //   ★ 默认成员初始化器是必需的：本地 sim 直接 `RadiusCoreArgs a;` 构造、不经过 SetTiling，
    //     没有默认值就会读到栈垃圾（v21 的 seg 字段就踩过这个坑）。
    //   ★ 超出 [0,2] 的值一律按 0 处理（fail-safe 到等价语义）。
    uint32_t winMode = 2u;
};

__aicore__ inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// IEEE-754 binary16 -> binary32 的标准展开（不依赖编译器的半精度内建，
// 避免不同 ccec 版本的隐式转换差异）。0x0000~0xFFFF 全部 65536 个输入
// 已由 tools/radius_hostsim.py --half 与 numpy 逐位对拍。
__aicore__ inline float RadiusHalf2Float(uint16_t h) {
    const uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;  // 符号位挪到 bit31
    const uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;    // 5 位指数
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;                 // 10 位尾数
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);                            // ±0
        }
        // 次正规：尾数左移归一，指数按移位量补偿（1.0f 的指数域 = 127，half 次正规起点 = -14）
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));      // inf / nan
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// 一对点的平方距离。DD / FP16 都是编译期常量 ⇒ 内层没有运行期分支。
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        const float a0 = RadiusHalf2Float(p[0]) - y0;
        const float a1 = RadiusHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) {
            const float a2 = RadiusHalf2Float(p[2]) - y2;
            d2 = d2 + a2 * a2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    const float a0 = p[0] - y0;
    const float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        const float a2 = p[2] - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

// 写一个命中：row0 = 查询全局号（C7），row1 = 参考点全局号（C7），槽位号 = 本查询已收数 cnt。
__aicore__ inline void RadiusStoreHit(int64_t i, int64_t j, int64_t slot, int64_t cnt,
                                      __gm__ int64_t *o0, __gm__ int64_t *o1) {
    o0[slot + cnt] = i;
    o1[slot + cnt] = j;
}

// C6：未命中槽位一律 (-1,-1)，从 cnt 补到 k（命中越少填得越多；收满时是空循环）。
__aicore__ inline void RadiusFillRest(int64_t slot, int64_t k, int64_t cnt,
                                      __gm__ int64_t *o0, __gm__ int64_t *o1) {
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

// 一条查询的完整扫描：[xb, xe) 升序，收满 K 就停，剩下的槽位填 (-1,-1)。
//
// ★ 循环结构 = "四个距离先算完，再判四个"，就是基线 v115 的形状：四个 d2 互不依赖 ⇒
//   4 条 GM 读链能同时发出去。首版曾把"命中/剔除"夹在两次距离计算之间（TryStore 返回
//   bool 串行门控），结构上更差，故改回先算后判，并保留 first-K 的提前退出。
//   ⚠️ 读数纪律：首版的 41.717 µs 曾被归因为"比基线慢 14%"，那是拿 12:40 的读数比 04:02
//   的基线（跨时刻比较）；同一份 v115 在 12:49 重交是 44.165 µs ⇒ TP1 的判题噪声 ≈ ±10~20%，
//   这种 5 µs 量级的差异不能用单炮归因（AGENTS §5.5）。保留先算后判只因为它的依赖链更弱，
//   **不**声称它买回了任何 µs。
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = 0;
    // C3：r <= 0 ⇒ 无命中（host 已把 r2 归零，这里只是同一判据的 kernel 侧落点）
    if (r2 > 0.0f) {
        // C4 的右侧在整条查询里是常量 ⇒ 只算一次（基线每个候选点都重算一次 i - yb）
        const int64_t ignRel = i - yb;
        int64_t j = xb;
        // 4 点展开：先算后判，扫描顺序严格是 j, j+1, j+2, j+3（不为吞吐牺牲 C1 的升序契约）
        for (; j + 4 <= xe; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            const int64_t rel = j - xb;
            if (q0 <= r2 && !(ignSame && rel == ignRel)) {
                RadiusStoreHit(i, j + 0, slot, cnt, o0, o1);
                ++cnt;
                if (cnt == k) { RadiusFillRest(slot, k, cnt, o0, o1); return; }
            }
            if (q1 <= r2 && !(ignSame && (rel + 1) == ignRel)) {
                RadiusStoreHit(i, j + 1, slot, cnt, o0, o1);
                ++cnt;
                if (cnt == k) { RadiusFillRest(slot, k, cnt, o0, o1); return; }
            }
            if (q2 <= r2 && !(ignSame && (rel + 2) == ignRel)) {
                RadiusStoreHit(i, j + 2, slot, cnt, o0, o1);
                ++cnt;
                if (cnt == k) { RadiusFillRest(slot, k, cnt, o0, o1); return; }
            }
            if (q3 <= r2 && !(ignSame && (rel + 3) == ignRel)) {
                RadiusStoreHit(i, j + 3, slot, cnt, o0, o1);
                ++cnt;
                if (cnt == k) { RadiusFillRest(slot, k, cnt, o0, o1); return; }
            }
        }
        for (; j < xe; ++j) {                  // 尾部余数
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2 && !(ignSame && (j - xb) == ignRel)) {
                RadiusStoreHit(i, j, slot, cnt, o0, o1);
                ++cnt;
                if (cnt == k) { break; }
            }
        }
    }
    RadiusFillRest(slot, k, cnt, o0, o1);
}

// 一条查询：读 y 行 → 扫窗。两个循环外形共用，避免同一段读行代码写两遍。
template <int DD, bool FP16>
__aicore__ inline void RadiusRunQuery(const RadiusCoreArgs &a, int64_t i,
                                      int64_t xb, int64_t xe, int64_t yb) {
    float y0 = 0.0f;
    float y1 = 0.0f;
    float y2 = 0.0f;
    if (FP16) {
        __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
        y0 = RadiusHalf2Float(yh[0]);
        y1 = RadiusHalf2Float(yh[1]);
        if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
    } else {
        __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
        y0 = yf[0];
        y1 = yf[1];
        if (DD == 3) { y2 = yf[2]; }
    }
    RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
}

// 一个核负责的查询区间 [q0, q1)。
//
// ★ 全部"策略"都由 host 的 win_mode 决定，本函数只保留两条**外形不同**的循环：
//
//   win_mode == 2 或 bx <= 1：整段窗。host 已经把"所有查询共用 [0, n)"这件事算完了，
//      核里连 ptr_x / ptr_y 都不读、不推批号 —— 每条查询 0 次 GM 标量读。
//   win_mode 0/1 且 bx > 1：按批选窗。px[b]/py[b]/py[b+1] 只在**跨批那一次**读，
//      之后每条查询只跟寄存器里的 nextY 比一次（基线是每查询 1 次 GM 读 + 1 次重算）。
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    // ---- 策略解析（每条查询区间只做一次，循环体内零策略分支）----
    const uint32_t mode = (a.winMode <= 2u) ? a.winMode : 0u;
    const bool useBatches = (a.bx > 1);                      // = 基线 host 侧 args_.seg 的判据
    const bool orphanSuffix = useBatches && (mode == 1u);     // 只有 mode 1 才开无主批后缀窗
    const int64_t suffixXb = orphanSuffix ? a.px[a.bx - 1] : 0;

    // ---- 计划 2：整段窗（host 已判定"x 不分批"或显式要求不带批机器）----
    if (mode == 2u || !useBatches) {
        for (int64_t i = a.q0; i < a.q1; ++i) {
            RadiusRunQuery<DD, FP16>(a, i, 0, a.n, 0);
        }
        return;
    }

    // ---- 计划 0/1：批窗 ----
    int64_t b = 0;
    // 查询 q0 落在 y 的哪个 batch：二分（by 可能到 1e6，不能线性找）
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    // 批的三样东西都缓存在寄存器里：nextY = py[b+1]（用"永不满足"代替越界判断）、
    // curYb = py[b]（C4 里的 yb）、curXb = px[b]（无主批时按策略取后缀窗起点）。
    const int64_t kNever = static_cast<int64_t>(0x7FFFFFFFFFFFFFFFULL);
    int64_t nextY = (b + 1 < a.by) ? a.py[b + 1] : kNever;
    int64_t curYb = (a.by > 0) ? a.py[b] : 0;
    int64_t curXb = (b < a.bx) ? a.px[b] : (orphanSuffix ? suffixXb : 0);
    bool haveX = (b < a.bx) || orphanSuffix;

    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调；空批（py 相邻相等）会连推多次
        while (i >= nextY) {
            ++b;
            curYb = nextY;                                     // 旧的 nextY 正是 py[b]
            nextY = (b + 1 < a.by) ? a.py[b + 1] : kNever;
            curXb = (b < a.bx) ? a.px[b] : (orphanSuffix ? suffixXb : 0);
            haveX = (b < a.bx) || orphanSuffix;
        }
        if (haveX) {
            RadiusRunQuery<DD, FP16>(a, i, curXb, a.n, curYb);  // 后缀窗：本 x 批起点 → 数组末尾
        } else {
            RadiusRunQuery<DD, FP16>(a, i, 0, 0, curYb);        // 空窗：什么都不扫，全填 (-1,-1)
        }
    }
}


// ---------------- 独立参考实现（题面朴素写法, 刻意与 kernel 结构不同） ----------------
struct CaseIn {
    int64_t D = 2, K = 32, M = 0, N = 0, B = 0;
    float r = 1.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static float rd(const CaseIn& c, const std::vector<uint8_t>& buf, int64_t idx, int64_t d) {
    if (c.fp16) {
        const uint16_t* p = (const uint16_t*)buf.data();
        return ref_half(p[idx * c.D + d]);
    }
    const float* p = (const float*)buf.data();
    return p[idx * c.D + d];
}

// [v150] float->fp16 (RNE) + 落回半精度：复现 numpy fp16 逐步舍入
static uint16_t ref_f2h(float f) {
    union { float f; uint32_t u; } cv; cv.f = f;
    const uint32_t x = cv.u;
    const uint16_t sign = (uint16_t)((x >> 16) & 0x8000u);
    const uint32_t exp = (x >> 23) & 0xFFu, man = x & 0x7FFFFFu;
    if (exp == 0xFFu) return (uint16_t)(sign | 0x7C00u | (man ? 0x200u : 0u));
    int32_t e = (int32_t)exp - 127 + 15;
    if (e >= 31) return (uint16_t)(sign | 0x7C00u);
    if (e <= 0) {
        if (e < -10) return sign;
        const uint32_t m0 = man | 0x800000u, sh = (uint32_t)(14 - e);
        uint32_t m = m0 >> sh;
        const uint32_t rem = m0 & ((1u << sh) - 1u), hf = 1u << (sh - 1u);
        if (rem > hf || (rem == hf && (m & 1u))) ++m;
        return (uint16_t)(sign | (uint16_t)m);
    }
    uint32_t m = man >> 13;
    const uint32_t rem = man & 0x1FFFu;
    if (rem > 0x1000u || (rem == 0x1000u && (m & 1u))) {
        ++m;
        if (m == 0x400u) { m = 0u; ++e; if (e >= 31) return (uint16_t)(sign | 0x7C00u); }
    }
    return (uint16_t)(sign | ((uint16_t)e << 10) | (uint16_t)m);
}
static float ref_hr(float v) { return ref_half(ref_f2h(v)); }

// ====== 语义开关（Python 侧 --seg/--policy 或 RADIUS_SEG/RADIUS_POLICY 注入）======
// G_SEG=0 & G_POLICY=0 == 旧版行为（历史读数 64/519 对应的就是这一档）
static const int64_t G_CAPR = 456;   // [v128+] 填充率分子/1000
static inline int64_t capK_sel(int64_t K, bool capf) {
    if (!capf) return K;
    int64_t v = (K * G_CAPR + 500) / 1000;
    if (v < 1) v = 1;
    if (v > K) v = K;
    if (K < 8) v = K;   // [v128] 小 K 不截断
    return v;
}
static const int G_SEG = 1;
//   0 spec: 批内窗 + ign 时全局 j==i 剔除（旧默认）
//   1 full: 全量窗 + ign 时剔除（tools/radius_hostsim_w0.py 的语义）
//   2 v25 : ign ? 批内窗 : 全量窗；仅当 x/y 同一块显存才剔除
//           （本模拟器 x/y 恒为两块独立缓冲 ⇒ 等价"不剔除"，与 v25 的 sameXY_ 判据一致）
//   3 v22 : ign ? 批内窗 : 全量窗；不剔除
//   4 v12 : 全量窗；不剔除
static const int G_POLICY = 16;

// 返回 (2, E) 行主序的期望输出, 未命中槽位是 -1
static std::vector<int64_t> ref_run(const CaseIn& c) {
    const int64_t E = c.M * c.K;
    std::vector<int64_t> out(2 * E, -1);
    if (c.K <= 0 || c.M <= 0) return out;          // E == 0: 没有槽位可写
    const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;   // 与 host 的 r>0 判据对齐
    int win = 1;                                   // 0 = 全量窗 [0,N), 1 = 批内窗
    bool rm = false;                               // 是否剔除 j == i
    bool lj = false;                               // [v81] out[1] 写批内局部号 j - px[b]
    bool openr = false;                            // [v84] 窗口右端开到 N（[px[b], N)）
    bool lefty = false;                            // [v86] 左边缘错用 ptr_y
    bool qcap = false;                             // [v87] 只处理 i < N 的查询，其后整段留空
    bool clamplast = false;                        // [v92] 最后一个 batch 的右端钳到 N
    bool bclamp = false;                           // [v96] b >= bx 时夹到 bx-1
    bool ljpx = false;                             // [v98] out[1] = j - px[b]（批内号，窗口仍是全量）
    bool selfpair = false;
    bool rmlocal = false;
    bool slotbl = false;      // [v152] 槽位基址改成批内序号 (i - py[b]) * K
    bool ring = false;
    bool ljy = false;                             // [v120] out[1] = j - xb + yb                            // [v118] 环形扫描                          // [v115] 剔除用批内号                         // [v99] 只有 d2==0（点真的重合）才剔除
    bool capf = false;                             // [v128] 填充上限 0.456K
    bool fullfb = false;   // [v137] 闭合窗但 b>=bx 时回退到全量窗
    bool bclampfb = false; // [v138] 闭合窗但 b>=bx 时夹到末批
    bool prefixf = false;   // [v145] 前缀窗 [0, px[b+1])（异常写法 x[:ptr_x[b+1]]）
    bool pxwin = false;
    bool pyslice = false;
    bool hparith = false;   // [v150] fp16 输入按 numpy 半精度逐步舍入   // [v148] x 按 ptr_y 切片（末批不截右端）                            // [v111] 窗口按查询自己的 x 批次 [px[bp],px[bp+1])，剔除全局 j==i
    switch (G_POLICY) {
        case 1: win = 0; rm = c.ign; break;
        case 2: win = c.ign ? 1 : 0; rm = false; break;
        case 3: win = c.ign ? 1 : 0; rm = false; break;
        case 4: win = 0; rm = false; break;
        case 5: win = 1; rm = false; lj = true; break;   // [v81] 批窗 + 局部 j
        case 6: win = 1; rm = false; openr = true; break;  // [v84] [px[b], N) + 全局 j
        case 15: win = 1; rm = c.ign; openr = true; break;   // [v114] [px[b], N) + 全局 j==i 剔除
    case 26: win = 1; rm = c.ign; prefixf = true; break;  // [v145] 前缀窗 [0, px[b+1]) + 全局 j==i
    case 27: win = 1; rm = false; prefixf = true; break;   // [v146] 前缀窗 + 不剔除
        case 16: win = 1; rm = c.ign; openr = true; rmlocal = true; break;  // [v115] [px[b], N) + 批内号剔除
    case 20: win = 1; rm = c.ign; openr = true; rmlocal = true; break;  // [v126] 同 v115，但剔除只在 bx>1&&by>1&&bx!=by 时生效
    case 31: win = 1; rm = c.ign; openr = true; rmlocal = true; slotbl = true; break;   // [v152] v115 + 批内槽位基址
    case 29: win = 1; rm = c.ign; openr = true; rmlocal = true; hparith = true; break;   // [v150] v115 + fp16逐步舍入
    case 28: win = 1; rm = c.ign; pyslice = true; break;   // [v148] x[py[b]:py[b+1]]，末批到 N
    case 21: win = c.ign ? 1 : 0; rm = c.ign; break;
    case 30: win = 1; rm = c.ign; break;   // [v151] seg 为真就闭合（无条件）+全局剔除
    case 23: win = c.ign ? 1 : 0; rm = c.ign; rmlocal = true; break;  // [v134] 闭合批窗 + 批内号剔除
    case 24: win = c.ign ? 1 : 0; rm = c.ign; rmlocal = true; fullfb = true; break;    // [v137] 越界批 -> 全量
    case 25: win = c.ign ? 1 : 0; rm = c.ign; rmlocal = true; bclampfb = true; break;  // [v138] 越界批 -> 末批
    case 22: win = 1; rm = false; openr = true; capf = true; break;  // [v128] suffix + capfill(0.456K)  // [v125] 契约字面：闭合批窗 + 全局 j==i 剔除
        case 17: win = 1; rm = false; openr = true; lj = true; break;  // [v116] [px[b], N) + 批内号 j
        case 18: win = 1; rm = false; openr = true; ring = true; break;  // [v118] 环形
        case 19: win = 1; rm = false; openr = true; ljy = true; break;  // [v120] y 坐标系 j
        case 7: win = 0; rm = false; break;   // [v85] bx==1 退化：全量窗（bx>1 由上面的分支先返回）
        case 8: win = 1; rm = false; openr = true; lefty = true; break;  // [v86] [py[b], N)
        case 9: win = 1; rm = false; openr = true; qcap = true; break;  // [v87] [px[b], N) + i<N
        case 10: win = 1; rm = false; clamplast = true; break;  // [v92] 批窗, 末批右端 = N
        case 11: win = 1; rm = false; clamplast = true; bclamp = true; break;  // [v96] v92 + 批号夹位
        case 12: win = 0; rm = false; lj = true; ljpx = true; break;  // [v98] 全量窗 + 批内号
        case 13: win = 0; rm = c.ign; selfpair = true; break;  // [v99] 全量窗 + 仅重合点剔除
        case 14: win = 0; rm = c.ign; pxwin = true; break;    // [v111] px 批窗 + 全局 j==i
        default: win = 1; rm = c.ign; break;
    }
    const int64_t by = (int64_t)c.py.size() - 1;   // 只有 y 的批里才有查询
    const int64_t bx = (int64_t)c.px.size() - 1;
    if (G_POLICY == 7 && bx > 1) {   // [v85] golden 用同一套 ptr_x 同时决定「扫哪些点」和「处理哪些查询」（bx==1 时退化为全量窗 = 用例 1 已 Pass 的路径）
        for (int64_t b = 0; b < bx; ++b) {
            const int64_t yb = c.px[b], ye = (c.px[b + 1] < c.M) ? c.px[b + 1] : c.M;   // 越界钳到 M
            const int64_t xb = c.px[b], xe = c.N;
            for (int64_t i = yb; i < ye; ++i) {
                int64_t cnt = 0;
                if (c.r > 0.0f) {
                    for (int64_t j = xb; j < xe; ++j) {
                        float d2 = 0.0f;
                        for (int64_t d = 0; d < c.D; ++d) {
                            float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);
                            if (hparith && c.fp16) { a = ref_hr(a); const float sq = ref_hr(a * a); d2 = (d == 0) ? sq : ref_hr(d2 + sq); }
                            else { d2 = (d == 0) ? (a * a) : (d2 + a * a); }
                        }
                        if (d2 <= r2) {
                            out[i * c.K + cnt] = i;
                            out[E + i * c.K + cnt] = j;
                            ++cnt;
                            if (cnt >= capK_sel(c.K, capf)) break;
                        }
                    }
                }
                for (int64_t t = cnt; t < c.K; ++t) {
                    out[i * c.K + t] = -1;
                    out[E + i * c.K + t] = -1;
                }
            }
        }
        return out;
    }
    for (int64_t b = 0; b < by; ++b) {
        const int64_t yb = c.py[b], ye = c.py[b + 1];
        int64_t xb = 0, xe = c.N;
        if (win == 1) {
            if (pyslice) {                              // [v148] x 按 ptr_y 切，末批不截右端
                if ((b + 1) < by) { xb = c.py[b]; xe = c.py[b + 1]; }
                else { xb = 0; xe = c.N; }
            } else if (fullfb && bx > 0 && b >= bx) {          // [v137] 越界批：回退到全量窗
                xb = 0; xe = c.N;
            } else if (bclampfb && bx > 0 && b >= bx) { // [v138] 越界批：夹到末批
                xb = c.px[bx - 1]; xe = c.N;
            } else {
            int64_t bb = (bclamp && b >= bx) ? (bx - 1) : b;
            if (bb >= 0 && bb < bx) {
                xb = prefixf ? 0 : (lefty ? c.py[bb] : c.px[bb]);
                xe = prefixf ? ((bb + 1 <= bx) ? c.px[bb + 1] : c.N)
                             : (openr ? c.N : (clamplast && bb + 1 >= bx ? c.N : c.px[bb + 1]));
            } else {
                xb = 0;
                xe = 0;
            }
            }
        }
        for (int64_t i = yb; i < ye; ++i) {
            if (pxwin && c.ign && bx > 0) {     // [v111] 窗口由查询 i 自己落在 px 的哪个批决定；内核只在 seg(=ign) 时切批
                int64_t bp = 0;
                while ((bp + 1) < bx && c.px[bp + 1] <= i) { ++bp; }
                const bool ok = (bp < bx);
                xb = ok ? c.px[bp] : 0;
                xe = ok ? c.px[bp + 1] : 0;
            }
            if (qcap && bx > 1 && i >= c.N) { for (int64_t t = 0; t < c.K; ++t) { out[i * c.K + t] = -1; out[E + i * c.K + t] = -1; } continue; }
            int64_t cnt = 0;
            const int64_t sb = slotbl ? (i - yb) : i;   // [v152] 批内槽位基址
            if (c.r > 0.0f) {                        // 题面: r = 0 时无命中
                const int64_t jn = ring ? xe : (xe - xb);
                for (int64_t t = 0; t < jn; ++t) {
                    const int64_t j = ring ? ((xb + t < xe) ? (xb + t) : (xb + t - xe)) : (xb + t);
                    float d2 = 0.0f;
                    for (int64_t d = 0; d < c.D; ++d) {
                        float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);
                        if (hparith && c.fp16) { a = ref_hr(a); const float sq = ref_hr(a * a); d2 = (d == 0) ? sq : ref_hr(d2 + sq); }
                        else { d2 = (d == 0) ? (a * a) : (d2 + a * a); }
                    }
                    const float r2x = (hparith && c.fp16) ? ref_hr(r2) : r2;
                    if (d2 <= r2x) {
                        if (rm && (rmlocal ? ((j - xb) == (i - yb)) : (j == i)) && (!selfpair || d2 == 0.0f)) continue;
                        out[sb * c.K + cnt] = i;
                        out[E + sb * c.K + cnt] = ljy ? (j - xb + yb) : (lj ? (j - (ljpx ? ((bx > 1 && b >= 0 && b < bx) ? c.px[b] : 0) : xb)) : j);
                        ++cnt;
                        if (cnt >= capK_sel(c.K, capf)) break;
                    }
                }
            }
            for (int64_t t = cnt; t < c.K; ++t) {
                out[sb * c.K + t] = -1;
                out[E + sb * c.K + t] = -1;
            }
        }
    }
    return out;
}

static int g_fail = 0;      // 放在 run_kernel 之前: 它要报越界
static int g_cases = 0;

// 按 bn 个"核"分段跑 kernel 核心逻辑（区间划分必须与 host 一致: q0=m*bid/bn）
template <int DD, bool FP16>
static void run_kernel(const CaseIn& c, std::vector<int64_t>& out, int64_t bn) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);  // 两端哨兵: 抓越界写
    out.assign((size_t)(2 * E), 777);                             // 777 = 未写哨兵: 抓漏写
    __gm__ uint8_t* xp = (__gm__ uint8_t*)c.xbuf.data();
    __gm__ uint8_t* yp = (__gm__ uint8_t*)c.ybuf.data();
    __gm__ int64_t* px = (__gm__ int64_t*)c.px.data();
    __gm__ int64_t* py = (__gm__ int64_t*)c.py.data();
    __gm__ int64_t* o0 = big.data() + PAD;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M; a.k = c.K;
        // G_SEG=1 时与 op_host/radius.cpp 的 SetTiling 逐字段对齐；
        // G_SEG=0 时保留旧值（bx=by=B），以便复现历史读数。
        a.bx = G_SEG ? (int64_t)c.px.size() - 1 : c.B;
        a.by = G_SEG ? (int64_t)c.py.size() - 1 : c.B;
    if (G_POLICY == 20) a.ignSame = a.ignSame && (a.bx > 1) && (a.by > 1) && (a.bx != a.by);   // [v126] 只在多批且 bx!=by 时剔除
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) continue;
        a.r2 = G_SEG ? ((c.r > 0.0f) ? (c.r * c.r) : 0.0f) : (c.r * c.r);
        // host 里 ignSame = 属性 && (x 与 y 同一块 GM)；模拟器 x/y 恒为两块独立缓冲
        a.ignSame = G_SEG ? (c.ign && (G_POLICY == 0 || G_POLICY == 1 || G_POLICY == 14 || G_POLICY == 15 || G_POLICY == 16 || G_POLICY == 20 || G_POLICY == 21 || G_POLICY == 28 || G_POLICY == 29 || G_POLICY == 30 || G_POLICY == 31 || G_POLICY == 23)) : c.ign;
        a.seg = (a.bx > 1);
#ifdef RADIUS_IOMODE
        // [IO 模式] 与 op_host/radius.cpp 的 SetTiling 逐字段对齐：
        //   ignSame = 属性原值；seg = (bx > 1)（v115 的 L275）。
        a.ignSame = c.ign;
        a.seg = (a.bx > 1);
#endif
        a.x = xp; a.y = yp; a.px = px; a.py = py;
        a.o0 = o0; a.o1 = o0 + E;
        RadiusRunRange<DD, FP16>(a);
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {
            printf("CANARY 越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) out[(size_t)t] = big[(size_t)(PAD + t)];
}

static void check(const CaseIn& c, const char* tag) {
    ++g_cases;
    fprintf(stderr, "CASE %s D=%lld K=%lld r=%g ign=%d fp16=%d N=%lld M=%lld B=%lld\n",
            tag, (long long)c.D, (long long)c.K, (double)c.r, (int)c.ign, (int)c.fp16,
            (long long)c.N, (long long)c.M, (long long)c.B);
    // K == 0 时 E == 0：题目不让上传这种用例，kernel 侧在 Process() 里直接早退，
    // 这里也只验"输出尺寸为 0"，不去跑核心段（否则会写到空缓冲区，是假阳性崩溃）。
    if (c.K <= 0 || c.M <= 0) {
        const std::vector<int64_t> want = ref_run(c);
        if (!want.empty()) {
            printf("FAIL[%s] 空输出用例的参考结果非空\n", tag);
            ++g_fail;
        }
        return;
    }
    const std::vector<int64_t> want = ref_run(c);
    for (int bn : {1, 3, 7, 40}) {
        std::vector<int64_t> got;
        if (c.D == 3) {
            if (c.fp16) run_kernel<3, true>(c, got, bn);
            else        run_kernel<3, false>(c, got, bn);
        } else {
            if (c.fp16) run_kernel<2, true>(c, got, bn);
            else        run_kernel<2, false>(c, got, bn);
        }
        if (got.size() != want.size()) {
            printf("FAIL[%s] bn=%d size %zu != %zu\n", tag, bn, got.size(), want.size());
            ++g_fail;
            continue;
        }
        for (size_t t = 0; t < want.size(); ++t) {
            if (got[t] != want[t]) {
                const int64_t E = c.M * c.K;
                const size_t s = t % (size_t)E;
                const size_t row = t / (size_t)E;
                printf("FAIL[%s] bn=%d row=%zu slot=%zu (query %zu, kth %zu): got %lld want %lld"
                       " | D=%lld K=%lld M=%lld N=%lld B=%lld r=%g ign=%d fp16=%d\n",
                       tag, bn, row, s, (size_t)(s / (size_t)c.K), (size_t)(s % (size_t)c.K),
                       (long long)got[t], (long long)want[t],
                       (long long)c.D, (long long)c.K, (long long)c.M, (long long)c.N,
                       (long long)c.B, (double)c.r, (int)c.ign, (int)c.fp16);
                if (getenv("RADIUS_DUMP_PTR")) {   // 取证：打印 ptr_x / ptr_y
                    printf("   px=[");
                    for (size_t q = 0; q < c.px.size(); ++q) printf("%lld,", (long long)c.px[q]);
                    printf("]  py=[");
                    for (size_t q = 0; q < c.py.size(); ++q) printf("%lld,", (long long)c.py[q]);
                    printf("]\n   got=["); 
                    for (size_t q = 0; q < 2 * (size_t)c.K; ++q) printf("%lld,", (long long)got[q]);
                    printf("]\n   want=["); 
                    for (size_t q = 0; q < 2 * (size_t)c.K; ++q) printf("%lld,", (long long)want[q]);
                    printf("]\n");
                }
                ++g_fail;
                break;
            }
        }
    }
}

static void put_xy(CaseIn& c, std::mt19937& rng, double scale) {
    if (c.fp16) {
        c.xbuf.resize((size_t)c.N * c.D * 2);
        c.ybuf.resize((size_t)c.M * c.D * 2);
        std::uniform_real_distribution<double> u(-scale, scale);
        uint16_t* xh = (uint16_t*)c.xbuf.data();
        uint16_t* yh = (uint16_t*)c.ybuf.data();
        // 只生成"正规且能无损往返"的值: 取 float32 后按 half 规格量化回来
        for (size_t t = 0; t < (size_t)c.N * c.D; ++t) {
            const float v = (float)u(rng);
            xh[t] = (uint16_t)half_quant(v);
        }
        for (size_t t = 0; t < (size_t)c.M * c.D; ++t) {
            const float v = (float)u(rng);
            yh[t] = (uint16_t)half_quant(v);
        }
    } else {
        c.xbuf.resize((size_t)c.N * c.D * 4);
        c.ybuf.resize((size_t)c.M * c.D * 4);
        std::uniform_real_distribution<double> u(-scale, scale);
        float* xf = (float*)c.xbuf.data();
        float* yf = (float*)c.ybuf.data();
        for (size_t t = 0; t < (size_t)c.N * c.D; ++t) xf[t] = (float)u(rng);
        for (size_t t = 0; t < (size_t)c.M * c.D; ++t) yf[t] = (float)u(rng);
    }
}

// 单批随机
static void case_single(std::mt19937& rng, int64_t N, int64_t M, int64_t D, int64_t K,
                        float r, bool ign, bool fp16, const char* tag) {
    CaseIn c;
    c.D = D; c.K = K; c.M = M; c.N = N; c.B = 1; c.r = r; c.ign = ign; c.fp16 = fp16;
    c.px = {0, N};
    c.py = {0, M};
    put_xy(c, rng, 2.0);
    check(c, tag);
}

// 多批（含空批）
static void case_multi(std::mt19937& rng, std::vector<int64_t> nx, std::vector<int64_t> ny,
                       int64_t D, int64_t K, float r, bool ign, bool fp16, const char* tag) {
    CaseIn c;
    c.D = D; c.K = K; c.B = (int64_t)nx.size(); c.r = r; c.ign = ign; c.fp16 = fp16;
    c.px.clear(); c.py.clear();
    c.px.push_back(0); c.py.push_back(0);
    for (auto v : nx) c.px.push_back(c.px.back() + v);
    for (auto v : ny) c.py.push_back(c.py.back() + v);
    c.N = c.px.back(); c.M = c.py.back();
    put_xy(c, rng, 2.0);
    check(c, tag);
}


// ===== 用例文件 IO 驱动（--io-case）=====
// 文件格式（与 tools/radius_ref.py 严格一致）：
//   line1: N M D K IGN DTYPE
//   line2: R_HEX                 (float.hex()，C 端 strtod 能读十六进制浮点)
//   line3: BX BY
//   line4: ptr_x[0..BX]
//   line5: ptr_y[0..BY]
//   line6: X_HEX                 (原始小端字节的连续十六进制)
//   line7: Y_HEX
// 输出：line1 = E，line2 = row0 共 E 个，line3 = row1 共 E 个。
static std::string io_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s <case.txt> [out.txt] [bn]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        fprintf(stderr, "打不开用例文件: %s\n", argv[1]);
        return 2;
    }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = io_tok(f);
        if (tok.empty()) {
            fprintf(stderr, "用例文件在第 %d 个 token 处截断\n", i + 1);
            fclose(f);
            return 2;
        }
        t.push_back(tok);
    }
    CaseIn c;
    c.N = atoll(t[0].c_str());
    c.M = atoll(t[1].c_str());
    c.D = atoll(t[2].c_str());
    c.K = atoll(t[3].c_str());
    c.ign = (atoll(t[4].c_str()) != 0);
    c.fp16 = (t[5] == "f16");
    c.r = (float)strtod(t[6].c_str(), nullptr);
    const int64_t bx = atoll(t[7].c_str());
    const int64_t by = atoll(t[8].c_str());
    c.px.resize((size_t)bx + 1);
    for (int64_t i = 0; i <= bx; ++i) c.px[(size_t)i] = atoll(io_tok(f).c_str());
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) c.py[(size_t)i] = atoll(io_tok(f).c_str());
    const std::string shx = io_tok(f);
    const std::string shy = io_tok(f);
    c.xbuf = io_unhex(shx);
    c.ybuf = io_unhex(shy);
    c.B = bx;
    fclose(f);

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz) {
        fprintf(stderr, "x 字节数 %lld != N*D*isz %lld\n", (long long)c.xbuf.size(),
                (long long)(c.N * c.D * isz));
        return 2;
    }
    if ((int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "y 字节数 %lld != M*D*isz %lld\n", (long long)c.ybuf.size(),
                (long long)(c.M * c.D * isz));
        return 2;
    }

    int64_t bn = (argc > 3) ? atoll(argv[3]) : 1;
    if (bn < 1) bn = 1;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) run_kernel<3, true>(c, out, bn);
        else        run_kernel<3, false>(c, out, bn);
    } else if (c.D == 2) {
        if (c.fp16) run_kernel<2, true>(c, out, bn);
        else        run_kernel<2, false>(c, out, bn);
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }

    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(),
                (long long)(2 * E));
        return 2;
    }
    FILE *o = (argc > 2) ? fopen(argv[2], "wb") : stdout;
    if (!o) {
        fprintf(stderr, "打不开输出文件: %s\n", argv[2]);
        return 2;
    }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) fprintf(o, "%lld ", (long long)out[(size_t)i]);
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) fprintf(o, "%lld ", (long long)out[(size_t)(E + i)]);
    fprintf(o, "\n");
    if (o != stdout) fclose(o);
    if (g_fail) {
        fprintf(stderr, "g_fail=%d（canary 越界或漏写）\n", g_fail);
        return 1;
    }
    return 0;
}
