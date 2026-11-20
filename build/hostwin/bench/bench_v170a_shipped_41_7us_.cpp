#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <random>
#include <algorithm>
#include <chrono>
#define __aicore__
#define __gm__
#define HAS_WINMODE 1

// ======== [CORE-BEGIN] ========
// [v170-hostwin] V170HOSTWIN-CORE-STAMP —— 本地 sim 用它核实"编进去的确实是本文件"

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
    // [v170] host 算出的窗策略 id：0 = 基线等价语义（默认），1 = 无主批沿用最后 x 批后缀窗。
    //   ★ 默认成员初始化器是必需的：本地 sim 直接 `RadiusCoreArgs a;` 构造、不经过 SetTiling，
    //     没有默认值就会读到栈垃圾（v21 的 seg 字段就踩过这个坑）。
    //   ★ 超出 [0,1] 的值一律按 0 处理（fail-safe 到等价语义）。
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

// 试一个候选点 j：命中且未被剔除就写进槽位 cnt 并 ++cnt；
// 返回 true 表示"本条查询已收满 K，可以停"。
template <int DD, bool FP16>
__aicore__ inline bool RadiusTryStore(__gm__ uint8_t *xbase, int64_t j,
                                      int64_t xb, int64_t i, int64_t yb,
                                      float y0, float y1, float y2, float r2,
                                      bool ignSame, int64_t slot, int64_t k,
                                      int64_t &cnt,
                                      __gm__ int64_t *o0, __gm__ int64_t *o1) {
    if (RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2) > r2) {
        return false;
    }
    if (ignSame && ((j - xb) == (i - yb))) {   // C4：批内下标相等才剔除
        return false;
    }
    o0[slot + cnt] = i;                        // C7：row0 = 查询全局号
    o1[slot + cnt] = j;                        // C7：row1 = 参考点全局号
    ++cnt;
    return cnt == k;                           // C5：first-K，收满即停
}

// 一条查询的完整扫描：[xb, xe) 升序，收满 K 就停，剩下的槽位填 (-1,-1)。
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
        bool full = false;
        int64_t j = xb;
        // 4 点展开：4 次判断落在同一轮里，压掉"读-算-判"的依赖停顿；
        // 扫描顺序严格是 j, j+1, j+2, j+3（不为吞吐牺牲 C1 的升序契约）。
        for (; j + 4 <= xe && !full; j += 4) {
            full = RadiusTryStore<DD, FP16>(xbase, j + 0, xb, i, yb, y0, y1, y2, r2,
                                            ignSame, slot, k, cnt, o0, o1);
            if (!full) {
                full = RadiusTryStore<DD, FP16>(xbase, j + 1, xb, i, yb, y0, y1, y2, r2,
                                                ignSame, slot, k, cnt, o0, o1);
            }
            if (!full) {
                full = RadiusTryStore<DD, FP16>(xbase, j + 2, xb, i, yb, y0, y1, y2, r2,
                                                ignSame, slot, k, cnt, o0, o1);
            }
            if (!full) {
                full = RadiusTryStore<DD, FP16>(xbase, j + 3, xb, i, yb, y0, y1, y2, r2,
                                                ignSame, slot, k, cnt, o0, o1);
            }
        }
        for (; j < xe && !full; ++j) {         // 尾部余数
            full = RadiusTryStore<DD, FP16>(xbase, j, xb, i, yb, y0, y1, y2, r2,
                                            ignSame, slot, k, cnt, o0, o1);
        }
    }
    // C6：未命中槽位一律 (-1,-1)；命中越少填得越多（密集命中时这笔成本为 0）。
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）。
//
// ★ v170 的核心：**窗策略在批循环之外一次性解析**。
//   v115 的循环体里每条查询都要重新走一遍 `if (a.seg) { if (b < a.bx) ... }`；
//   这里把"按不按批选窗"和"无主批怎么办"两个判断提到循环外，
//   循环体里只剩 b < bx 这一个数据相关的分支（模式 0 的常规路径与 v115 逐位相同）。
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    // ---- 策略解析（一次）----
    // useBatches 与基线 host 侧 args_.seg 的判据完全一致：bx > 1 才按批选窗。
    const bool useBatches = (a.bx > 1);
    // 无主批（b >= bx）是否沿用最后一个 x 批的后缀窗：只有 win_mode == 1 才开。
    const bool orphanSuffix = useBatches && (a.winMode == 1u);
    int64_t suffixXb = 0;
    if (orphanSuffix) {
        suffixXb = a.px[a.bx - 1];   // 最后一个 x 批的起点；仅在 mode 1 时读
    }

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

    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
        // C4 的 yb 口径与基线一致：按批选窗时用 py[b]，否则 0
        const int64_t yb = useBatches ? a.py[b] : 0;

        int64_t xb = 0;
        int64_t xe = a.n;
        if (useBatches) {
            if (b < a.bx) {
                xb = a.px[b];        // 后缀窗：本 x 批起点 → 数组末尾
                xe = a.n;
            } else if (orphanSuffix) {
                xb = suffixXb;       // [v170] mode 1：无主批沿用最后 x 批的后缀窗
                xe = a.n;
            } else {
                xb = 0;              // mode 0：无主批空窗（什么都不扫，全填 -1）
                xe = 0;
            }
        }

        // 查询行 y[i, :]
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
}



static double now_ns() {
    using clk = std::chrono::steady_clock;
    return std::chrono::duration<double, std::nano>(clk::now().time_since_epoch()).count();
}

int main(int argc, char **argv) {
    // argv: bx by M N D K mode rep
    const int bx = argc > 1 ? atoi(argv[1]) : 1;
    const int by = argc > 2 ? atoi(argv[2]) : 1;
    const int M  = argc > 3 ? atoi(argv[3]) : 512;
    const int N  = argc > 4 ? atoi(argv[4]) : 2048;
    const int D  = argc > 5 ? atoi(argv[5]) : 3;
    const int K  = argc > 6 ? atoi(argv[6]) : 32;
    const int mode = argc > 7 ? atoi(argv[7]) : 0;
    const int rep  = argc > 8 ? atoi(argv[8]) : 7;
    const float r  = 0.45f;

    std::mt19937 g(20261117u);
    std::uniform_real_distribution<float> u(-1.0f, 1.0f);
    std::vector<float> x((size_t)N * D), y((size_t)M * D);
    for (auto &v : x) v = u(g);
    for (auto &v : y) v = u(g);

    std::vector<int64_t> out((size_t)2 * M * K, 0);
    std::vector<int64_t> px(bx + 1), py(by + 1);
    for (int i = 0; i <= bx; ++i) px[i] = (int64_t)N * i / bx;
    for (int i = 0; i <= by; ++i) py[i] = (int64_t)M * i / by;

    RadiusCoreArgs a;
    a.m = M; a.k = K; a.by = by; a.bx = bx; a.n = N;
    a.q0 = 0; a.q1 = M;
    a.r2 = r * r;
    a.ignSame = true;
    a.x = (uint8_t *)x.data();
    a.y = (uint8_t *)y.data();
    a.px = px.data();
    a.py = py.data();
    a.o0 = out.data();
    a.o1 = out.data() + (size_t)M * K;
#ifdef HAS_WINMODE
    a.winMode = (uint32_t)mode;
#else
    a.seg = (bx > 1);
#endif

    RadiusRunRange<3, false>(a);              // warmup，同时校验不崩
    std::vector<double> ts;
    for (int t = 0; t < rep; ++t) {
        std::fill(out.begin(), out.end(), 7);  // 抹掉上一轮，防止编译器把写折叠
        const double t0 = now_ns();
        RadiusRunRange<3, false>(a);
        ts.push_back(now_ns() - t0);
    }
    int64_t cks = 0;
    for (auto v : out) cks += v;
    std::sort(ts.begin(), ts.end());
    printf("med %10.1f us  min %10.1f us  cks %lld\n", ts[ts.size() / 2] / 1e3, ts[0] / 1e3,
           (long long)cks);
    return 0;
}
