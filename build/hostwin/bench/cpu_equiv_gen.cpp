#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <random>
#include <algorithm>
#define __aicore__
#define __gm__

// ======== [CORE-BEGIN] ========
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
    uint32_t winMode = 0;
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
// ★ 循环结构 = "四个距离先算完，再判四个"。这是基线 v115 的形状，也是真机 mV 级差异的来源：
//   四个 d2 互不依赖 ⇒ 4 条 GM 读链能同时发出去；一旦把"命中/剔除"的判断夹在两次距离计算
//   之间（v170 第一版用返回 bool 的 TryStore 串行门控），读链被数据相关的分支挡住，
//   实测就从 36.637 µs 掉到 41.717 µs（同一 shape、同一判题机、相邻两炮）。
//   这里改回"先算后判"，同时保留 first-K 的提前退出（收满 ⇒ 补尾 ⇒ return）。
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


namespace cpuprobe {

static inline float BitsToFloat(uint32_t u) {
    float f = 0.0f;
    __builtin_memcpy(&f, &u, sizeof(f));
    return f;
}

// 与 op_kernel/radius.cpp::RadiusHalf2Float 逐位同构
static inline float Half2Float(uint16_t h) {
    const uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;
    const uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;
    if (e == 0u) {
        if (m == 0u) {
            return BitsToFloat(s);
        }
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return BitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return BitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return BitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

template <int DD, bool FP16>
static inline float Dist2(const uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        const uint16_t *p = reinterpret_cast<const uint16_t *>(base) + j * DD;
        const float a0 = Half2Float(p[0]) - y0;
        const float a1 = Half2Float(p[1]) - y1;
        volatile float t = a0 * a0;
        t = t + a1 * a1;
        float d2 = t;
        if (DD == 3) {
            const float a2 = Half2Float(p[2]) - y2;
            volatile float t2 = d2;
            d2 = t2 + a2 * a2;
        }
        return d2;
    }
    const float *p = reinterpret_cast<const float *>(base) + j * DD;
    const float a0 = p[0] - y0;
    const float a1 = p[1] - y1;
    volatile float t = a0 * a0;
    t = t + a1 * a1;
    float d2 = t;
    if (DD == 3) {
        const float a2 = p[2] - y2;
        volatile float t2 = d2;
        d2 = t2 + a2 * a2;
    }
    return d2;
}

// 一条查询：窗解析 + 升序扫描 + first-K 截断 + 尾部 (-1,-1)，与 kernel 同构
template <int DD, bool FP16>
static void ScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                      const uint8_t *xbase, float y0, float y1, float y2,
                      float r2, int64_t k, bool ign_same,
                      int64_t *o0, int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = 0;
    if (r2 > 0.0f) {                       // C3：r <= 0 ⇒ 整条查询无命中
        const int64_t ign_rel = i - yb;    // C4 右侧在整条查询里是常量
        for (int64_t j = xb; (j < xe) && (cnt < k); ++j) {
            const float d2 = Dist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (ign_same && ((j - xb) == ign_rel)) {
                    continue;              // C4：同点位剔除，不占槽位
                }
                if (cnt < k) {             // C1：first-K 按扫描序
                    o0[slot + cnt] = i;    // C7：全局查询号
                    o1[slot + cnt] = j;    // C7：全局参考点号
                    ++cnt;
                }
            }
        }
    }
    for (int64_t c = cnt; c < k; ++c) {    // C6：未命中槽位 (-1,-1)
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

// 整段：窗策略解析与 kernel 的 RadiusRunRange 完全一致（这里在 host 上就是朴素实现）
template <int DD, bool FP16>
static void Run(const uint8_t *x, const uint8_t *y, const int64_t *px, const int64_t *py,
                int64_t n, int64_t m, int64_t k, int64_t bx, int64_t by,
                uint32_t win_mode, float r2, bool ign_same, int64_t *out) {
    int64_t *o0 = out;
    int64_t *o1 = out + m * k;
    const bool has_batches = (win_mode != 2u) && (bx > 1);
    int64_t b = 0;
    for (int64_t i = 0; i < m; ++i) {
        int64_t xb = 0;
        int64_t xe = n;
        int64_t yb = 0;
        if (has_batches) {
            while ((b + 1 < by) && (py[b + 1] <= i)) {
                ++b;
            }
            yb = py[b];
            if (b < bx) {
                xb = px[b];
                xe = n;
            } else if (win_mode == 1u) {
                xb = (bx > 0) ? px[bx - 1] : 0;
                xe = n;
            } else {
                xb = 0;
                xe = 0;               // 空窗：什么都不扫，全填 (-1,-1)
            }
        }
        float y0 = 0.0f;
        float y1 = 0.0f;
        float y2 = 0.0f;
        if (FP16) {
            const uint16_t *ry = reinterpret_cast<const uint16_t *>(y) + i * DD;
            y0 = Half2Float(ry[0]);
            y1 = Half2Float(ry[1]);
            if (DD == 3) {
                y2 = Half2Float(ry[2]);
            }
        } else {
            const float *ry = reinterpret_cast<const float *>(y) + i * DD;
            y0 = ry[0];
            y1 = ry[1];
            if (DD == 3) {
                y2 = ry[2];
            }
        }
        ScanQuery<DD, FP16>(i, xb, xe, yb, x, y0, y1, y2, r2, k, ign_same, o0, o1);
    }
}

}

// ---- 用例生成 ----
struct Cas {
    int D, M, N, K, bx, by, mode;
    float r;
    bool ign, fp16;
};

static uint16_t f2h(float v) {
    uint32_t u; memcpy(&u, &v, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    const int32_t  e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    const uint32_t m = u & 0x7FFFFFu;
    if (e <= 0) return (uint16_t)s;
    if (e >= 31) return (uint16_t)(s | 0x7C00u);
    uint32_t out = s | ((uint32_t)e << 10) | (m >> 13);
    const uint32_t rest = m & 0x1FFFu;
    if (rest > 0x1000u || (rest == 0x1000u && (out & 1u))) ++out;
    return (uint16_t)out;
}

int main() {
    std::mt19937 g(20261117u);
    std::uniform_int_distribution<int> uD(2, 3), uM(1, 40), uN(1, 60), uK(1, 8),
        uBx(0, 6), uBy(0, 8), uMode(0, 2), uIgn(0, 1), uFp16(0, 1);
    std::uniform_real_distribution<float> uX(-1.0f, 1.0f);
    const float rset[5] = {0.0f, 0.15f, 0.45f, 1.0f, 3.0f};

    int total = 0, bad = 0;
    for (int ci = 0; ci < 400; ++ci) {
        Cas c;
        c.D = uD(g); c.M = uM(g); c.N = uN(g); c.K = uK(g);
        c.bx = uBx(g); c.by = uBy(g); c.mode = uMode(g);
        c.ign = uIgn(g) != 0; c.fp16 = uFp16(g) != 0;
        c.r = rset[ci % 5];

        // 输入：x/y 同分布；约 1/3 的用例把 y 的若干行直接抄 x 的行（让 ign 真的起作用）
        const bool copyRows = (ci % 3 == 0) && (c.M <= c.N);
        std::vector<float> xf((size_t)c.N * c.D), yf((size_t)c.M * c.D);
        for (auto &v : xf) v = (float)((int)(uX(g) * 100.0f)) / 100.0f;
        for (auto &v : yf) v = uX(g);
        if (copyRows) {
            for (int i = 0; i < c.M; ++i)
                for (int d = 0; d < c.D; ++d) yf[(size_t)i * c.D + d] = xf[(size_t)i * c.D + d];
        }

        std::vector<float> xbuf((size_t)c.N * c.D), ybuf((size_t)c.M * c.D);
        std::vector<uint16_t> xh((size_t)c.N * c.D), yh((size_t)c.M * c.D);
        if (c.fp16) {
            for (size_t i = 0; i < xf.size(); ++i) xh[i] = f2h(xf[i]);
            for (size_t i = 0; i < yf.size(); ++i) yh[i] = f2h(yf[i]);
        } else {
            xbuf = xf; ybuf = yf;
        }
        const uint8_t *xp = c.fp16 ? (const uint8_t *)xh.data() : (const uint8_t *)xbuf.data();
        const uint8_t *yp = c.fp16 ? (const uint8_t *)yh.data() : (const uint8_t *)ybuf.data();

        // 批指针：非降、首 0 尾全长
        std::vector<int64_t> px(c.bx + 1), py(c.by + 1);
        for (int i = 0; i <= c.bx; ++i) px[i] = c.bx ? (int64_t)c.N * i / c.bx : 0;
        for (int i = 0; i <= c.by; ++i) py[i] = c.by ? (int64_t)c.M * i / c.by : 0;

        const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        const size_t ecnt = (size_t)2 * c.M * c.K;

        // ---- kernel 侧 ----
        std::vector<int64_t> o_k(ecnt, 0x7F7F7F7F);
        RadiusCoreArgs a;
        a.n = c.N; a.m = c.M; a.k = c.K; a.bx = c.bx; a.by = c.by;
        a.q0 = 0; a.q1 = c.M;
        a.ignSame = c.ign;
        a.r2 = r2;
        a.x = (uint8_t *)xp; a.y = (uint8_t *)yp;
        a.px = px.data(); a.py = py.data();
        a.o0 = o_k.data(); a.o1 = o_k.data() + (size_t)c.M * c.K;
        a.winMode = (uint32_t)c.mode;
        if (c.D == 2) { if (c.fp16) RadiusRunRange<2, true>(a); else RadiusRunRange<2, false>(a); }
        else          { if (c.fp16) RadiusRunRange<3, true>(a); else RadiusRunRange<3, false>(a); }

        // ---- CPU 侧（探针 B 的真身） ----
        std::vector<int64_t> o_c(ecnt, 0x7F7F7F7F);
        if (c.D == 2) { if (c.fp16) cpuprobe::Run<2, true>(xp, yp, px.data(), py.data(), c.N, c.M, c.K, c.bx, c.by, (uint32_t)c.mode, r2, c.ign, o_c.data());
                        else        cpuprobe::Run<2, false>(xp, yp, px.data(), py.data(), c.N, c.M, c.K, c.bx, c.by, (uint32_t)c.mode, r2, c.ign, o_c.data()); }
        else          { if (c.fp16) cpuprobe::Run<3, true>(xp, yp, px.data(), py.data(), c.N, c.M, c.K, c.bx, c.by, (uint32_t)c.mode, r2, c.ign, o_c.data());
                        else        cpuprobe::Run<3, false>(xp, yp, px.data(), py.data(), c.N, c.M, c.K, c.bx, c.by, (uint32_t)c.mode, r2, c.ign, o_c.data()); }

        ++total;
        int diff = 0;
        for (size_t i = 0; i < ecnt; ++i) if (o_k[i] != o_c[i]) ++diff;
        if (diff) {
            ++bad;
            if (bad <= 6) {
                printf("MISMATCH case=%d D=%d fp16=%d M=%d N=%d K=%d bx=%d by=%d mode=%d r=%.2f ign=%d  diff=%d/%zu\n",
                       ci, c.D, (int)c.fp16, c.M, c.N, c.K, c.bx, c.by, c.mode, c.r, (int)c.ign, diff, ecnt);
                int shown = 0;
                for (size_t i = 0; i < ecnt && shown < 6; ++i)
                    if (o_k[i] != o_c[i]) { printf("    idx=%zu kernel=%lld cpu=%lld\n", i,
                        (long long)o_k[i], (long long)o_c[i]); ++shown; }
            }
        }
    }
    printf("\ntotal=%d  mismatch=%d\n", total, bad);
    printf("%s\n", bad ? "CPU EQUIV FAIL" : "CPU EQUIV PASS");
    return bad ? 1 : 0;
}
