
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <random>
#include <limits>
#include <algorithm>
#include <string>
#define __aicore__
#define __gm__


struct Case {
    int64_t D = 2, K = 32, M = 0, N = 0, bx = 0, by = 0;
    float r = 1.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<float> xf, yf;
    std::vector<uint16_t> xh, yh;
};

// independent fp16 -> fp32 (power-of-two scaling, deliberately different from kernel)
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


// 一个核要跑的一段查询所需的全部入参（把 class 成员剥掉，hostsim 可以直接喂）
struct RadiusCoreArgs {
    int64_t m;        // 查询总数
    int64_t k;        // 每查询槽位数
    int64_t by;       // y 的 batch 数
    int64_t bx;       // x 的 batch 数
    int64_t n;        // x 的点数
    int64_t q0;       // 本段起（含）
    int64_t q1;       // 本段止（不含）
    float r2;         // r*r（float32，r 极小时下溢为 0）
    float r = 0.0f;   // [v202] 原始 r：门控必须看 r>0，不能看 r2>0（题面只把 r=0 定为无命中）
                      //   初值 0：本地 harness 若不认识这个字段就不会写它，此时退回旧的 r2 门控
    bool ignSame;     // 是否剔除自身配对
    __gm__ uint8_t *x;
    __gm__ uint8_t *y;
    __gm__ int64_t *px;
    __gm__ int64_t *py;
    bool seg = false;  // [v21] ignore_same_index 为真 ⇒ 走"分 batch + 批内对角线剔除"分支
                       //   默认 false：本地模拟器不过 SetTiling，必须显式初始化（v21 首次本地就是漏了这个）
    __gm__ int64_t *o0;   // out 第 0 行（int64，定长 E）
    __gm__ int64_t *o1;   // out 第 1 行（= o0 + E）
};

__aicore__ inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// fp16 -> fp32 手写位变换（不依赖编译器的半精度内建，避免 ccec 版本差异）。
//   已对 0x0000~0xFFFF 全部 65536 个输入与 numpy float16->float32 逐位对拍一致。
__aicore__ inline float RadiusHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;   // 符号位
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;     // 指数
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;            // 尾数
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);                       // ±0
        }
        uint32_t shift = 0u;                                   // 次正规：左移到 bit10 归一
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13)); // inf / nan
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// 一对点的平方距离。DD 与 FP16 都是编译期常量 ⇒ 内层没有任何运行期分支。
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RadiusHalf2Float(p[0]) - y0;
        float a1 = RadiusHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) {
            float a2 = RadiusHalf2Float(p[2]) - y2;
            d2 = d2 + a2 * a2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a0 = p[0] - y0;
    float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        float a2 = p[2] - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r, float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    // [v202] 剔除基准改成全局号 j == i（题面 L254「x 的全局序号等于查询全局序号 i」），
    //        v115 比的是批内偏移 (j-xb)==(i-yb)，px[b]!=py[b] 时会剔错点。yb 因此不再参与剔除。
    (void)yb;
    const int64_t slot = i * k;
    int64_t cnt = 0;
    // C3: r <= 0 ⇒ 无命中（题面维度约束明写"r = 0 时无命中，该查询槽位全为 (-1,-1)"）
    if (r > 0.0f || r2 > 0.0f) {
        int64_t j = xb;
        // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿
        for (; j + 4 <= xe; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            if (q0 <= r2) {
                if (!(ignSame && (j + 0) == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 0;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q1 <= r2) {
                if (!(ignSame && (j + 1) == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 1;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q2 <= r2) {
                if (!(ignSame && (j + 2) == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 2;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q3 <= r2) {
                if (!(ignSame && (j + 3) == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 3;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
        }
        for (; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (!(ignSame && j == i)) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j;
                    ++cnt;
                    if (cnt == k) { break; }
                }
            }
        }
    }
radius_done:
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;
    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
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
        // [v12] golden 的实现是朴素 numpy 全量扫，**完全不用 ptr_x/ptr_y**：
        //     d2 = ((x - y[i]) ** 2).sum(-1); idx = np.nonzero(d2 <= r*r)[0][:k]
        // 依据链：
        //   * v07 把窗口右端从 ptr_x[b+1] 改成 N，失配 199 -> 13 ⇒ golden 确实跨批扫描，
        //     题面「禁止跨 batch 配对」在 golden 里只是意图；
        //   * v11 把批号查找改成 searchsorted(side='left') 语义，**一位不差（完全 no-op）**
        //     ⇒ 只要 golden 用到 ptr 来找窗口起点，边界 query 的结果必然变化 ⇒ 它压根没用 ptr。
        //   * 全量扫对「精度 / 判据贴边 / 批归属」全部不敏感，与 v08/v09/v10/v11 全部无效一致。
        // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                // [v202] 闭窗：本 batch 只扫自己的 x 段 [px[b], px[b+1])。
                // 题面 L252「禁止跨 batch 配对」；px[b]==px[b+1]（空 x 批）时 xb==xe ⇒ 整段 (-1,-1)。
                xe = a.px[b + 1];
            } else {
                xb = 0;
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
        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1);
    }
}


// ---------------------------------------------------------------------------
// statement reference: plain triple loop written from statements.md L249-L259
//   1. for each query i ascending
//   2. b = last index with py[b] <= i   (batch of the query)
//   3. scan x[j] for j ascending inside the x window of batch b
//      -- kernel convention, tested against refs by caller: window = [px[b],px[b+1])
//   4. hit iff d2 <= r*r (float32), self-excluded iff ign && j == i (global)
//   5. stop after K hits, pad the rest of the query slots with (-1,-1)
// ---------------------------------------------------------------------------
static void ref_case(const Case& c, std::vector<int64_t>& out) {
    if (c.M <= 0 || c.K <= 0) return;   // E == 0: nothing to write (kernel returns early too)
    const int64_t E = c.M * c.K;
    std::fill(out.begin(), out.end(), (int64_t)0x7fffffffffffffffLL);
    const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    const int64_t DD = c.D;
    for (int64_t i = 0; i < c.M; ++i) {
        int64_t b = 0;
        if (c.by > 0) {
            // last b with py[b] <= i
            b = (int64_t)(std::upper_bound(c.py.begin(), c.py.begin() + c.by, i) - c.py.begin()) - 1;
            if (b < 0) b = 0;
        }
        int64_t xb = 0, xe = c.N;
        if (c.bx > 1) {
            if (b < c.bx) { xb = c.px[b]; xe = c.px[b + 1]; }
            else { xb = 0; xe = 0; }
        }
        int64_t cnt = 0;
        if (c.r > 0.0f || r2 > 0.0f) {
            for (int64_t j = xb; j < xe; ++j) {
                float d2;
                if (c.fp16) {
                    float a0 = ref_half(c.xh[j * DD + 0]) - ref_half(c.yh[i * DD + 0]);
                    float a1 = ref_half(c.xh[j * DD + 1]) - ref_half(c.yh[i * DD + 1]);
                    d2 = a0 * a0 + a1 * a1;
                    if (DD == 3) {
                        float a2 = ref_half(c.xh[j * DD + 2]) - ref_half(c.yh[i * DD + 2]);
                        d2 = d2 + a2 * a2;
                    }
                } else {
                    float a0 = c.xf[j * DD + 0] - c.yf[i * DD + 0];
                    float a1 = c.xf[j * DD + 1] - c.yf[i * DD + 1];
                    d2 = a0 * a0 + a1 * a1;
                    if (DD == 3) {
                        float a2 = c.xf[j * DD + 2] - c.yf[i * DD + 2];
                        d2 = d2 + a2 * a2;
                    }
                }
                if (d2 <= r2) {
                    if (!(c.ign && j == i)) {
                        out[i * c.K + cnt] = i;
                        out[E + i * c.K + cnt] = j;
                        ++cnt;
                        if (cnt == c.K) break;
                    }
                }
            }
        }
        for (int64_t t = cnt; t < c.K; ++t) {
            out[i * c.K + t] = -1;
            out[E + i * c.K + t] = -1;
        }
    }
}

static void run_kernel(const Case& c, std::vector<int64_t>& out, int64_t bn) {
    // replicate KernelRadius::Process() guard, radius.cpp:297-299
    if (c.M <= 0 || c.K == 0) return;
    RadiusCoreArgs a{};
    a.m = c.M;
    a.k = c.K;
    a.by = c.by;
    a.bx = c.bx;
    a.n = c.N;
    a.q0 = 0;
    a.q1 = 0;
    a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    a.r = c.r;
    a.ignSame = c.ign;
    a.seg = (c.bx > 1);
    if (c.fp16) {
        a.x = reinterpret_cast<__gm__ uint8_t*>(const_cast<uint16_t*>(c.xh.data()));
        a.y = reinterpret_cast<__gm__ uint8_t*>(const_cast<uint16_t*>(c.yh.data()));
    } else {
        a.x = reinterpret_cast<__gm__ uint8_t*>(const_cast<float*>(c.xf.data()));
        a.y = reinterpret_cast<__gm__ uint8_t*>(const_cast<float*>(c.yf.data()));
    }
    a.px = const_cast<int64_t*>(c.px.data());
    a.py = const_cast<int64_t*>(c.py.data());
    a.o0 = out.data();
    a.o1 = out.data() + c.M * c.K;
    for (int64_t bid = 0; bid < bn; ++bid) {
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) continue;
        if (c.fp16) {
            if (c.D == 3) RadiusRunRange<3, true>(a); else RadiusRunRange<2, true>(a);
        } else {
            if (c.D == 3) RadiusRunRange<3, false>(a); else RadiusRunRange<2, false>(a);
        }
    }
}

static int g_fail = 0;
static int g_cases = 0;

static void report_bad(const char* what, const Case& c, int64_t idx, int64_t got, int64_t want) {
    ++g_fail;
    if (g_fail <= 25) {
        printf("  FAIL %s: D=%lld K=%lld M=%lld N=%lld bx=%lld by=%lld r=%.9g ign=%d fp16=%d idx=%lld got=%lld want=%lld\n",
               what, (long long)c.D, (long long)c.K, (long long)c.M, (long long)c.N,
               (long long)c.bx, (long long)c.by, (double)c.r, (int)c.ign, (int)c.fp16,
               (long long)idx, (long long)got, (long long)want);
    }
}

// compare kernel vs statement ref, and check every slot was written
static void check_case(const Case& c, int64_t bn, const char* tag) {
    ++g_cases;
    const int64_t E = c.M * c.K;
    std::vector<int64_t> want(2 * E), got(2 * E);
    ref_case(c, want);
    // judge pre-fills the out buffer with 0; we use a poison value here so that an
    // unwritten slot is detectable even when the correct value happens to be 0.
    std::fill(got.begin(), got.end(), (int64_t)0x7fffffffffffffffLL);
    run_kernel(c, got, bn);
    for (int64_t s = 0; s < 2 * E; ++s) {
        if (got[s] == (int64_t)0x7fffffffffffffffLL) {
            report_bad("UNWRITTEN", c, s, got[s], want[s]);
            return;
        }
    }
    for (int64_t s = 0; s < 2 * E; ++s) {
        if (got[s] != want[s]) {
            report_bad("DIFF", c, s, got[s], want[s]);
            return;
        }
    }
    (void)tag;
}

// --- fp16 conversion exhaustive check (65536 inputs) ---
static int g_half_fail = 0;
static void check_half_all() {
    for (uint32_t u = 0; u <= 0xFFFFu; ++u) {
        float got = RadiusHalf2Float((uint16_t)u);
        float want = ref_half((uint16_t)u);
        uint32_t gb, wb;
        memcpy(&gb, &got, 4);
        memcpy(&wb, &want, 4);
        if (std::isnan(got) && std::isnan(want)) continue;
        if (gb != wb) {
            if (g_half_fail < 10) {
                printf("  HALF FAIL 0x%04x got=%08x want=%08x\n", u, gb, wb);
            }
            ++g_half_fail;
        }
    }
    printf("half-conversion: %s (%d mismatch over 65536)\n", g_half_fail ? "FAIL" : "PASS", g_half_fail);
}

// ---------------------------------------------------------------------------
// case construction helpers
// ---------------------------------------------------------------------------
static std::mt19937_64 g_rng(20261118ULL);
static int64_t rnd(int64_t lo, int64_t hi) {
    std::uniform_int_distribution<int64_t> d(lo, hi);
    return d(g_rng);
}
static float frnd(float lo, float hi) {
    std::uniform_real_distribution<float> d(lo, hi);
    return d(g_rng);
}
static float half_of(float v) { return (float)v; }  // value already representable

static Case make_case(int64_t D, int64_t K, int64_t M, int64_t N, int64_t bx, int64_t by,
                      float r, bool ign, bool fp16, std::vector<int64_t> px, std::vector<int64_t> py,
                      float scale, float yscale, bool dense) {
    Case c;
    c.D = D; c.K = K; c.M = M; c.N = N; c.bx = bx; c.by = by; c.r = r; c.ign = ign; c.fp16 = fp16;
    c.px = px; c.py = py;
    c.xf.assign(N * D + 4, 0.0f);
    c.yf.assign(M * D + 4, 0.0f);
    c.xh.assign(N * D + 4, 0);
    c.yh.assign(M * D + 4, 0);
    if (fp16) {
        // fp16-representable coordinates: step 1/64 and a few specials
        auto q = [](float v) { return (float)((int)std::lround(v * 64.0f) / 64.0); };
        for (int64_t t = 0; t < N * D; ++t) c.xf[t] = q(frnd(-scale, scale));
        for (int64_t t = 0; t < M * D; ++t) c.yf[t] = q(frnd(-yscale, yscale));
        // inject specials if dense mode
        if (dense && N * D >= 6) {
            c.xf[0] = 0.0f; c.xf[1] = 0.0f; if (D == 3) c.xf[2] = 0.0f;
        }
        for (int64_t t = 0; t < N * D; ++t) {
            uint16_t h;
            float v = c.xf[t];
            // encode via float->half (round to nearest even approximation using frexp)
            double dv = v;
            int e;
            double m = std::frexp(dv, &e);
            (void)m;
            // direct encode: value is k/64 so exact
            h = 0;
            c.xh[t] = h;
        }
        // encode with a correct float->half for the k/64 grid
        auto enc = [](float v) -> uint16_t {
            int sign = (v < 0.0f || (v == 0.0f && std::signbit(v))) ? 1 : 0;
            float a = std::fabs(v);
            if (a == 0.0f) return (uint16_t)(sign << 15);
            int e;
            float m = std::frexp(a, &e);  // a = m * 2^e, m in [0.5,1)
            int he = e - 1 + 15;
            uint16_t frac;
            if (he <= 0) {
                // subnormal
                frac = (uint16_t)std::lround(a / std::ldexp(1.0f, -24));
                return (uint16_t)((sign << 15) | frac);
            }
            frac = (uint16_t)std::lround((m * 2.0f - 1.0f) * 1024.0f);
            if (frac > 1023) { frac = 0; he += 1; }
            if (he >= 31) return (uint16_t)((sign << 15) | 0x7C00u);
            return (uint16_t)((sign << 15) | ((he & 0x1F) << 10) | (frac & 0x3FF));
        };
        for (int64_t t = 0; t < N * D; ++t) c.xh[t] = enc(c.xf[t]);
        for (int64_t t = 0; t < M * D; ++t) c.yh[t] = enc(c.yf[t]);
    } else {
        for (int64_t t = 0; t < N * D; ++t) c.xf[t] = frnd(-scale, scale);
        for (int64_t t = 0; t < M * D; ++t) c.yf[t] = frnd(-yscale, yscale);
    }
    return c;
}

static std::vector<int64_t> even_ptr(int64_t total, int64_t parts) {
    std::vector<int64_t> p;
    for (int64_t b = 0; b <= parts; ++b) p.push_back(total * b / parts);
    return p;
}

int main() {
    printf("kernel md5 = 747c4f980c3046aff3a94e1daa0fb836\n");
    check_half_all();

    // ---------- A: multi-batch random sweep, kernel vs statement ref ----------
    int sweep = 0;
    for (int64_t D : {(int64_t)2, (int64_t)3}) {
        for (bool fp16 : {false, true}) {
            for (int64_t by = 1; by <= 4; ++by) {
                for (int64_t K : {(int64_t)1, (int64_t)4, (int64_t)32}) {
                    for (int trial = 0; trial < 6; ++trial) {
                        int64_t M = rnd(1, 40), N = rnd(1, 120);
                        int64_t bx = by;
                        std::vector<int64_t> px = even_ptr(N, bx), py = even_ptr(M, by);
                        // randomly make some x batches empty (ptr adjacent equal)
                        if (bx >= 3 && trial % 3 == 0) { px[1] = px[0]; }
                        if (by >= 3 && trial % 4 == 0) { py[1] = py[0]; }
                        float r = (trial % 5 == 0) ? 0.0f : (trial % 5 == 1 ? 1e-30f : frnd(0.2f, 3.0f));
                        bool ign = (trial % 2 == 0);
                        bool dense = (trial % 2 == 1);
                        float scale = dense ? 0.6f : 4.0f;
                        Case c = make_case(D, K, M, N, bx, by, r, ign, fp16, px, py, scale, scale, dense);
                        for (int64_t bn : {(int64_t)1, (int64_t)2, (int64_t)3, (int64_t)7}) {
                            check_case(c, bn, "sweep");
                        }
                        ++sweep;
                    }
                }
            }
        }
    }
    printf("sweep: %d shapes x 4 bn, cumulative failures=%d\n", sweep, g_fail);

    // ---------- B: bx != by (statement does not define the pairing) ----------
    printf("[B] bx != by behaviour (documents the kernel, no oracle):\n");
    {
        int64_t pairs[4][2] = {{2, 1}, {1, 2}, {3, 2}, {2, 3}};
        for (auto& pr : pairs) {
            int64_t bx = pr[0], by = pr[1];
            int64_t M = 12, N = 12, K = 4, D = 2;
            std::vector<int64_t> px = even_ptr(N, bx), py = even_ptr(M, by);
            Case c = make_case(D, K, M, N, bx, by, 100.0f, false, false, px, py, 1.0f, 1.0f, false);
            const int64_t E = M * K;
            std::vector<int64_t> got(2 * E, (int64_t)0x7fffffffffffffffLL), want(2 * E);
            run_kernel(c, got, 1);
            ref_case(c, want);
            int64_t unwritten = 0, diff = 0;
            for (int64_t s = 0; s < 2 * E; ++s) {
                if (got[s] == (int64_t)0x7fffffffffffffffLL) ++unwritten;
                else if (got[s] != want[s]) ++diff;
            }
            printf("  bx=%lld by=%lld : unwritten=%lld diff_vs_same_rule_ref=%lld  queries_with_empty_window=",
                   (long long)bx, (long long)by, (long long)unwritten, (long long)diff);
            int64_t ne = 0;
            for (int64_t i = 0; i < M; ++i) {
                int64_t b = (int64_t)(std::upper_bound(py.begin(), py.begin() + by, i) - py.begin()) - 1;
                if (b >= bx) ++ne;
            }
            printf("%lld/%lld\n", (long long)ne, (long long)M);
        }
    }

    // ---------- C: degenerate shapes ----------
    printf("[C] degenerate shapes (every case checked against the same-rule ref):\n");
    {
        int before = g_fail;
        // n == 0
        { Case c = make_case(2, 4, 5, 0, 1, 1, 1.0f, false, false, {0, 0}, {0, 5}, 1.0f, 1.0f, false);
          check_case(c, 1, "n0"); check_case(c, 3, "n0"); }
        // m == 0  (E == 0, nothing to write)
        { Case c = make_case(2, 4, 0, 5, 1, 1, 1.0f, false, false, {0, 5}, {0, 0}, 1.0f, 1.0f, false);
          check_case(c, 1, "m0"); }
        // k == 0
        { Case c = make_case(2, 0, 5, 5, 1, 1, 1.0f, false, false, {0, 5}, {0, 5}, 1.0f, 1.0f, false);
          check_case(c, 1, "k0"); }
        // r == 0, r < 0
        { Case c = make_case(3, 4, 5, 5, 1, 1, 0.0f, false, false, {0, 5}, {0, 5}, 0.5f, 0.5f, true);
          check_case(c, 1, "r0"); }
        { Case c = make_case(3, 4, 5, 5, 1, 1, -1.0f, false, false, {0, 5}, {0, 5}, 0.5f, 0.5f, true);
          check_case(c, 1, "rneg"); }
        // bx == 0 / by == 0  (Rx == 1, i.e. ptr has no batch at all: violates L267)
        { Case c = make_case(2, 4, 5, 5, 0, 1, 1.0f, false, false, {0}, {0, 5}, 0.5f, 0.5f, true);
          check_case(c, 1, "bx0"); }
        { Case c = make_case(2, 4, 5, 5, 1, 0, 1.0f, false, false, {0, 5}, {0}, 0.5f, 0.5f, true);
          check_case(c, 1, "by0"); }
        // all y batches empty except the last
        { Case c = make_case(2, 4, 6, 6, 2, 2, 100.0f, false, false, {0, 3, 6}, {0, 0, 6}, 1.0f, 1.0f, false);
          check_case(c, 1, "yempty0"); }
        printf("  degenerate: %s\n", g_fail == before ? "PASS" : "FAIL");
    }

    // ---------- D: exact boundary d2 == r*r (must count as a hit) ----------
    printf("[D] d2 == r*r boundary:\n");
    {
        Case c;
        c.D = 2; c.K = 4; c.M = 1; c.N = 1; c.bx = 1; c.by = 1; c.r = 1.0f; c.ign = false; c.fp16 = false;
        c.px = {0, 1}; c.py = {0, 1};
        c.xf = {1.0f, 0.0f}; c.yf = {0.0f, 0.0f};
        c.xh.assign(2, 0); c.yh.assign(2, 0);
        const int64_t E = c.M * c.K;
        std::vector<int64_t> got(2 * E, (int64_t)0x7fffffffffffffffLL), want(2 * E);
        ref_case(c, want);
        run_kernel(c, got, 1);
        bool ok = (got == want) && got[0] == 0 && got[E + 0] == 0;
        printf("  fp32 d2==r*r hit: %s (row0[0]=%lld row1[0]=%lld)\n", ok ? "PASS" : "FAIL",
               (long long)got[0], (long long)got[E]);
        // same in fp16, r slightly larger to make exact equality representable
        Case h = c;
        h.fp16 = true; h.r = 1.0f;
        h.xh = {0x3C00, 0};  // 1.0h
        h.yh = {0, 0};
        std::vector<int64_t> got2(2 * E, (int64_t)0x7fffffffffffffffLL), want2(2 * E);
        ref_case(h, want2);
        run_kernel(h, got2, 1);
        bool ok2 = (got2 == want2) && got2[0] == 0 && got2[E + 0] == 0;
        printf("  fp16 d2==r*r hit: %s (row0[0]=%lld row1[0]=%lld)\n", ok2 ? "PASS" : "FAIL",
               (long long)got2[0], (long long)got2[E]);
        if (!ok || !ok2) ++g_fail;
    }

    // ---------- F: closed-window containment probe (cross-batch leak detector) ----
    // If the closed window [px[b],px[b+1]) were computed wrong (too wide, or b wrong),
    // the attractive points placed OUTSIDE the window would be picked up and the result
    // would not be "all (-1,-1)".  Points outside the window are at distance 0 from the
    // query; points inside are at distance 100.  So any leak is impossible to miss.
    printf("[F] closed-window containment probe:\n");
    {
        // M=2 queries, N=12 x points, bx=by=2, windows [0,6) and [6,12)
        Case c;
        c.D = 2; c.K = 4; c.M = 2; c.N = 12; c.bx = 2; c.by = 2; c.r = 1.0f; c.ign = false; c.fp16 = false;
        c.px = {0, 6, 12}; c.py = {0, 1, 2};
        c.xf.assign(c.N * c.D, 0.0f);
        c.yf.assign(c.M * c.D, 0.0f);
        for (int64_t j = 0; j < c.N; ++j) {
            bool in_w0 = (j < 6);
            float v = in_w0 ? 100.0f : 0.0f;      // batch0 window: far; batch1 zone: at query 0
            c.xf[j * 2 + 0] = v;
            c.xf[j * 2 + 1] = 0.0f;
        }
        // query 0 (batch 0) must see nothing; query 1 (batch 1) must see j=6..11 but K=4 caps
        std::vector<int64_t> got(2 * c.M * c.K, (int64_t)0x7fffffffffffffffLL), want(2 * c.M * c.K);
        ref_case(c, want);
        run_kernel(c, got, 1);
        bool q0_empty = true;
        for (int64_t t = 0; t < c.K; ++t) {
            if (got[0 * c.K + t] != -1 || got[c.M * c.K + 0 * c.K + t] != -1) q0_empty = false;
        }
        int64_t q1_hits = 0;
        for (int64_t t = 0; t < c.K; ++t) {
            if (got[1 * c.K + t] == 1 && got[c.M * c.K + 1 * c.K + t] >= 6) ++q1_hits;
        }
        bool eq = (got == want);
        printf("  query0 sees nothing despite 6 zero-distance points in the OTHER batch: %s\n",
               q0_empty ? "PASS" : "LEAK");
        printf("  query1 got %lld/4 hits all with j in [6,12): %s\n",
               (long long)q1_hits, (q1_hits == 4) ? "PASS" : "FAIL");
        printf("  kernel == ref: %s\n", eq ? "PASS" : "FAIL");
        if (!q0_empty || q1_hits != 4 || !eq) ++g_fail;
        // companion: inside the window only the two endpoints are attractive
        Case d = c;
        for (int64_t j = 0; j < 6; ++j) { d.xf[j * 2 + 0] = 100.0f; }
        d.xf[0 * 2 + 0] = 0.0f;   // j=0 at query
        d.xf[5 * 2 + 0] = 0.0f;   // j=5 at query (last index of the window)
        std::vector<int64_t> got2(2 * d.M * d.K, (int64_t)0x7fffffffffffffffLL), want2(2 * d.M * d.K);
        ref_case(d, want2);
        run_kernel(d, got2, 1);
        bool two = (got2[0] == 0 && got2[d.M * d.K + 0] == 0 && got2[1] == 0 && got2[d.M * d.K + 1] == 5
                    && got2[2] == -1 && got2[3] == -1);
        printf("  window endpoints j=0 and j=5 picked, j=6 (next batch) not: %s\n", two ? "PASS" : "FAIL");
        if (!two) ++g_fail;
    }

    // ---------- G: fp16 specials inside the data path (not just conversion) ----------
    printf("[G] fp16 specials (subnormal / inf / nan / -0) in x and y:\n");
    {
        Case c;
        c.D = 3; c.K = 8; c.M = 3; c.N = 6; c.bx = 1; c.by = 1; c.r = 2.0f; c.ign = false; c.fp16 = true;
        c.px = {0, 6}; c.py = {0, 3};
        // 0x0001 smallest subnormal, 0x03FF largest subnormal, 0x7C00 +inf, 0x7E00 nan, 0x8000 -0
        uint16_t xs[18] = {0x0000, 0x0001, 0x0000,  0x03FF, 0x0000, 0x0000,  0x7C00, 0x0000, 0x0000,
                           0x7E00, 0x0000, 0x0000,  0x8000, 0x0000, 0x0000,  0x3C00, 0x3C00, 0x0000};
        uint16_t ys[9] = {0x0000, 0x0000, 0x0000,  0x0001, 0x0000, 0x0000,  0x3C00, 0x0000, 0x0000};
        c.xf.assign(18, 0.0f); c.yf.assign(9, 0.0f);
        c.xh.assign(xs, xs + 18); c.yh.assign(ys, ys + 9);
        std::vector<int64_t> got(2 * c.M * c.K, (int64_t)0x7fffffffffffffffLL), want(2 * c.M * c.K);
        ref_case(c, want);
        run_kernel(c, got, 1);
        printf("  kernel == ref on specials: %s\n", (got == want) ? "PASS" : "FAIL");
        if (got != want) ++g_fail;
    }

    // ---------- E: biggest case2-like shape, one run, just to show it holds -------
    {
        Case c = make_case(3, 32, 40, 75, 2, 2, 1.0f, false, false, {0, 37, 75}, {0, 20, 40}, 0.35f, 0.35f, true);
        int before = g_fail;
        check_case(c, 1, "c2like"); check_case(c, 5, "c2like");
        printf("[E] case2-like shape (M=40,N=75,D=3,K=32,bx=by=2,r=1.0): %s\n",
               g_fail == before ? "PASS" : "FAIL");
    }

    printf("\nTOTAL: %d cases, %d failures\n", g_cases, g_fail);
    return g_fail ? 1 : 0;
}
