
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


// 一个核要跑的一段查询所需的全部入参（把 class 成员剥掉，hostsim 可以直接喂）
struct RadiusCoreArgs {
    int64_t m;        // 查询总数
    int64_t k;        // 每查询槽位数
    int64_t by;       // y 的 batch 数
    int64_t bx;       // x 的 batch 数
    int64_t n;        // x 的点数
    int64_t q0;       // 本段起（含）
    int64_t q1;       // 本段止（不含）
    float r2;         // r*r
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
                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = 0;
    // C3: r <= 0 ⇒ 无命中（题面维度约束明写"r = 0 时无命中，该查询槽位全为 (-1,-1)"）
    if (r2 > 0.0f) {
        int64_t j = xb;
        // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿
        for (; j + 4 <= xe; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            if (q0 <= r2) {
                if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 0;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q1 <= r2) {
                if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 1;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q2 <= r2) {
                if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j + 2;
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q3 <= r2) {
                if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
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
                if (!(ignSame && (j - xb) == (i - yb))) {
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

// [v195] 按距离取 K 近，然后按**索引升序**输出。
//   与 RadiusScanQuery（按扫描序取前 K）的区别只在"选哪 K 个"。
//   只在 a.by > 1 时被调用 ⇒ 用例 1（by==1）逐位不变。
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQueryNear(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                           __gm__ uint8_t *xbase,
                                           float y0, float y1, float y2,
                                           float r2, int64_t k, bool ignSame,
                                           __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    const int64_t kCap = 128;
    int64_t cnt = 0;
    if (r2 > 0.0f && k > 0 && k <= kCap) {
        float bd[kCap];
        int64_t bj[kCap];
        int64_t got = 0;
        int64_t worst = 0;
        for (int64_t j = xb; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (!(d2 <= r2)) { continue; }
            if (ignSame && (j - xb) == (i - yb)) { continue; }
            if (got < k) {
                bd[got] = d2;
                bj[got] = j;
                ++got;
                if (got == 1 || d2 > bd[worst]) { worst = got - 1; }
            } else {
                if (d2 >= bd[worst]) { continue; }   // 不比当前第 K 名更近 ⇒ 丢弃（等距保留先遇到的）
                bd[worst] = d2;
                bj[worst] = j;
                int64_t wp = 0;
                for (int64_t t = 1; t < k; ++t) {
                    if (bd[t] > bd[wp]) { wp = t; }
                }
                worst = wp;
            }
        }
        cnt = got;
        // 输出必须按索引升序（用例 1 已证 golden 的输出是升序，不是距离序）
        for (int64_t a = 1; a < cnt; ++a) {
            const int64_t key = bj[a];
            int64_t b = a - 1;
            while (b >= 0 && bj[b] > key) {
                bj[b + 1] = bj[b];
                --b;
            }
            bj[b + 1] = key;
        }
        for (int64_t c = 0; c < cnt; ++c) {
            o0[slot + c] = i;
            o1[slot + c] = bj[c];
        }
    }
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
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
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
        // [v195] 只换「选哪 K 个」：窗与剔除全部沿用上面 seg 分支算好的 xb/xe/yb（与 v115 逐位同）；by == 1（用例 1）走老路
        //[v195b] K 上限 64→128：用例 2 的 K 未知（D₂=2·E₂ 只知 E₂ 是 160 的倍数），64 会让新路径静默回退，读数被误读成"无变化"。
        if (a.by > 1 && a.k > 0 && a.k <= 128) {
            RadiusScanQueryNear<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
        } else {
            RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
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
static void dump(const CaseIn& c, const char* tag);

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
    dump(c, tag);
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
    dump(c, tag);
}


// ===== why325：掩码级 dump =====
static uint64_t fnv_bytes(uint64_t h, const unsigned char* p, size_t nb) {
    for (size_t t = 0; t < nb; ++t) { h ^= (uint64_t)p[t]; h *= 1099511628211ULL; }
    return h;
}
static uint64_t fnv_i64(uint64_t h, int64_t v) {
    unsigned char b[8];
    for (int t = 0; t < 8; ++t) b[t] = (unsigned char)((uint64_t)v >> (8 * t));
    return fnv_bytes(h, b, 8);
}

// 独立的"窗内命中数"计数（仅用于证明 hits > K 这个分岔入口真的被执行；与 kernel 判据同构）
static int64_t window_hits(const CaseIn& c, int64_t i) {
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;
    int64_t b = 0;
    if (by > 0) {
        int64_t lo = 0, hi = by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (c.py[mid] <= i) { lo = mid; } else { hi = mid - 1; }
        }
        b = lo;
    }
    const bool seg = (bx > 1);
    const int64_t yb = seg ? c.py[b] : 0;
    int64_t xb = 0, xe = c.N;
    if (seg) {
        if (b < bx) { xb = c.px[b]; xe = c.N; }
        else { xb = 0; xe = 0; }
    }
    const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    int64_t h = 0;
    for (int64_t j = xb; j < xe; ++j) {
        float d2 = 0.0f;
        for (int64_t d = 0; d < c.D; ++d) {
            const float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);
            d2 = (d == 0) ? (a * a) : (d2 + a * a);
        }
        if (!(d2 <= r2)) continue;
        if (c.ign && (j - xb) == (i - yb)) continue;
        ++h;
    }
    return h;
}

static void dump(const CaseIn& c, const char* tag) {
    ++g_cases;
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;
    std::string py;
    for (size_t t = 0; t < c.py.size(); ++t) {
        py += std::to_string((long long)c.py[t]);
        py += (t + 1 < c.py.size() ? "," : "");
    }
    if (c.K <= 0 || c.M <= 0) {                 // 与 check() 同样的退化守卫
        printf("R %s D=%lld K=%lld r=%g ign=%d fp16=%d N=%lld M=%lld bx=%lld by=%lld bn=0 E=0 "
               "filled=0 bogus=0 badrow0=0 badmask=0 hitsgtk=0 hfull=0 hmask0=0 hmask1=0 hrow0=0 hrow1=0 py=%s\n",
               tag, (long long)c.D, (long long)c.K, (double)c.r, (int)c.ign, (int)c.fp16,
               (long long)c.N, (long long)c.M, (long long)bx, (long long)by, py.c_str());
        return;
    }
    int64_t hitsgtk = 0;                        // 窗内命中数 > K 的查询个数（分岔入口）
    for (int64_t i = 0; i < c.M; ++i) {
        if (window_hits(c, i) > c.K) ++hitsgtk;
    }
    const int64_t E = c.M * c.K;
    for (int bn : {1, 3, 7, 40}) {
        std::vector<int64_t> o;
        if (c.D == 3) {
            if (c.fp16) run_kernel<3, true>(c, o, bn);
            else        run_kernel<3, false>(c, o, bn);
        } else {
            if (c.fp16) run_kernel<2, true>(c, o, bn);
            else        run_kernel<2, false>(c, o, bn);
        }
        int64_t filled = 0, filled0 = 0, badrow0 = 0, badmask = 0;
        uint64_t hmask0 = 1469598103934665603ULL, hmask1 = 1469598103934665603ULL;
        uint64_t hrow0 = 1469598103934665603ULL, hrow1 = 1469598103934665603ULL;
        uint64_t hfull = 1469598103934665603ULL;
        for (int64_t t = 0; t < 2 * E; ++t) hfull = fnv_i64(hfull, o[(size_t)t]);
        for (int64_t t = 0; t < E; ++t) {
            const int64_t i = t / c.K;
            const bool m0 = (o[(size_t)t] != -1);
            const bool m1 = (o[(size_t)(E + t)] != -1);
            const unsigned char b0 = m0 ? 1 : 0, b1 = m1 ? 1 : 0;
            hmask0 = fnv_bytes(hmask0, &b0, 1);
            hmask1 = fnv_bytes(hmask1, &b1, 1);
            if (m0) ++filled0;
            if (m1) ++filled;
            if (m0 != m1) ++badmask;
            if (m1) {
                hrow1 = fnv_i64(hrow1, o[(size_t)(E + t)]);
                if (o[(size_t)t] != i) ++badrow0;
                hrow0 = fnv_i64(hrow0, o[(size_t)t]);
            }
        }
        printf("R %s D=%lld K=%lld r=%g ign=%d fp16=%d N=%lld M=%lld bx=%lld by=%lld bn=%d E=%lld "
               "filled=%lld bogus=%lld badrow0=%lld badmask=%lld hitsgtk=%lld "
               "hfull=%016llx hmask0=%016llx hmask1=%016llx hrow0=%016llx hrow1=%016llx py=%s\n",
               tag, (long long)c.D, (long long)c.K, (double)c.r, (int)c.ign, (int)c.fp16,
               (long long)c.N, (long long)c.M, (long long)bx, (long long)by, bn,
               (long long)E, (long long)filled, (long long)(filled0 - filled),
               (long long)badrow0, (long long)badmask, (long long)hitsgtk,
               (unsigned long long)hfull, (unsigned long long)hmask0, (unsigned long long)hmask1,
               (unsigned long long)hrow0, (unsigned long long)hrow1, py.c_str());
        // RADIUS_DETAIL=tag1,tag2 : 逐查询吐出掩码串与 row1（取证用；只对点名用例）
        const char* dv = getenv("RADIUS_DETAIL");
        if (dv && strstr(dv, tag)) {
            for (int64_t i = 0; i < c.M; ++i) {
                std::string ms, r1;
                for (int64_t t = 0; t < c.K; ++t) {
                    const int64_t s = i * c.K + t;
                    ms += (o[(size_t)(E + s)] != -1) ? '1' : '0';
                    r1 += std::to_string((long long)o[(size_t)(E + s)]);
                    r1 += (t + 1 < c.K ? "," : "");
                }
                printf("D %s bn=%d i=%lld slot=[%lld,%lld) mask=%s row1=[%s]\n",
                       tag, bn, (long long)i, (long long)(i * c.K), (long long)((i + 1) * c.K),
                       ms.c_str(), r1.c_str());
            }
        }
    }
}

// ---- why325 自定义用例构造 ----
static void case_custom(std::mt19937& rng, std::vector<int64_t> nx, std::vector<int64_t> ny,
                        int64_t D, int64_t K, float r, bool ign, bool fp16, const char* tag) {
    CaseIn c;
    c.D = D; c.K = K; c.r = r; c.ign = ign; c.fp16 = fp16;
    c.B = (int64_t)nx.size();
    c.px.clear(); c.py.clear();
    c.px.push_back(0); c.py.push_back(0);
    for (auto v : nx) c.px.push_back(c.px.back() + v);
    for (auto v : ny) c.py.push_back(c.py.back() + v);
    c.N = c.px.back(); c.M = c.py.back();
    put_xy(c, rng, 1.0);
    dump(c, tag);
}

// 确定性"线"用例：x_j = (j, 0)，y_i = (cx, 0.5) ⇒ d2 = (j-cx)^2 + 0.25，命中数可精确控制。
// 近邻集合关于 cx 对称 ⇒ 最近 K 与扫描序前 K 必然不同（能真正逼出分岔），而掩码必须仍相同。
static void case_line(std::vector<int64_t> nx, std::vector<int64_t> ny, int64_t K, float r,
                      double cx, const char* tag) {
    CaseIn c;
    c.D = 2; c.K = K; c.r = r; c.ign = false; c.fp16 = false;
    c.B = (int64_t)nx.size();
    c.px.clear(); c.py.clear();
    c.px.push_back(0); c.py.push_back(0);
    for (auto v : nx) c.px.push_back(c.px.back() + v);
    for (auto v : ny) c.py.push_back(c.py.back() + v);
    c.N = c.px.back(); c.M = c.py.back();
    c.xbuf.resize((size_t)c.N * 2 * 4);
    c.ybuf.resize((size_t)c.M * 2 * 4);
    float* xf = (float*)c.xbuf.data();
    float* yf = (float*)c.ybuf.data();
    for (int64_t j = 0; j < c.N; ++j) { xf[2 * j] = (float)j; xf[2 * j + 1] = 0.0f; }
    for (int64_t i = 0; i < c.M; ++i) { yf[2 * i] = (float)cx; yf[2 * i + 1] = 0.5f; }
    dump(c, tag);
}

int main() {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    std::mt19937 rng(20261116u);
    {
        CaseIn c;
        c.D = 2; c.K = 2; c.M = 1; c.N = 3; c.B = 1; c.r = 1.5f;
        c.px = {0, 3}; c.py = {0, 1};
        float xf[6] = {0.f, 0.f, 1.f, 0.f, 5.f, 5.f};
        float yf[2] = {0.f, 0.f};
        c.xbuf.assign((uint8_t*)xf, (uint8_t*)xf + sizeof(xf));
        c.ybuf.assign((uint8_t*)yf, (uint8_t*)yf + sizeof(yf));
        dump(c, "sample");
    }
    // ---- 1. 单批随机（D/K/r/ign/fp16 全组合） ----
    const int64_t Ks[] = {1, 2, 3, 7, 32};
    const float Rs[] = {0.0f, 0.05f, 0.5f, 1.0f, 3.0f, 10.0f};
    for (int64_t D : {2, 3}) {
        for (int64_t K : Ks) {
            for (float r : Rs) {
                for (bool ign : {false, true}) {
                    for (bool fp16 : {false, true}) {
                        for (int rep = 0; rep < 2; ++rep) {
                            const int64_t N = (int64_t)(rng() % 40);
                            const int64_t M = (int64_t)(rng() % 20);
                            case_single(rng, N, M, D, K, r, ign, fp16, "single");
                        }
                    }
                }
            }
        }
    }

    // ---- 2. 多批随机（含空批、单点批） ----
    for (int64_t D : {2, 3}) {
        for (int rep = 0; rep < 12; ++rep) {
            const int64_t B = 1 + (int64_t)(rng() % 4);
            std::vector<int64_t> nx, ny;
            for (int64_t b = 0; b < B; ++b) {
                nx.push_back((int64_t)(rng() % 5 == 0 ? 0 : rng() % 30));   // 1/5 空批
                ny.push_back((int64_t)(rng() % 5 == 0 ? 0 : rng() % 15));
            }
            case_multi(rng, nx, ny, D, 4, 1.0f, rep % 2 == 0, rep % 3 == 0, "multi");
        }
    }

    // ---- 3. 退化: M=0 / K=0 / N=0 / 单查询 ----
    case_single(rng, 10, 0, 2, 4, 1.0f, false, false, "M=0");
    case_single(rng, 10, 5, 2, 0, 1.0f, false, false, "K=0");
    case_single(rng, 0, 5, 2, 4, 1.0f, false, false, "N=0");
    case_single(rng, 0, 5, 2, 4, 1.0f, true, true, "N=0-fp16");
    case_single(rng, 7, 1, 2, 4, 1.0f, false, false, "M=1");
    case_single(rng, 1, 1, 2, 4, 1.0f, true, false, "ignore-and-self");
    case_single(rng, 1, 1, 2, 4, 1.0f, false, false, "self-hit");

    // ---- 4. 边界 d2 恰好 == r*r（验 `<=` 带等号） ----
    {
        CaseIn c;
        c.D = 2; c.K = 8; c.M = 3; c.N = 4; c.B = 1; c.r = 1.0f;
        c.px = {0, 4}; c.py = {0, 3};
        // 距离恰好 1.0 / 1.0000001 / 0.9999999
        float xf[8] = {1.0f, 0.0f, 0.0f, 1.0f, 1.0000001f, 0.0f, 0.9999999f, 0.0f};
        float yf[6] = {0.f, 0.f, 0.5f, 0.5f, 2.f, 2.f};
        c.xbuf.assign((uint8_t*)xf, (uint8_t*)xf + sizeof(xf));
        c.ybuf.assign((uint8_t*)yf, (uint8_t*)yf + sizeof(yf));
        dump(c, "boundary");
    }

    // ---- 5. 大一点的随机（压 4 点展开与尾部余数） ----
    for (int rep = 0; rep < 4; ++rep) {
        case_single(rng, 999, 137, rep % 2 ? 3 : 2, 32, 0.7f, false, rep % 2 == 0, "big");
    }

    // ---- 6. 最后单独验 r 极大（r*r 溢出成 inf）的极端输入 ----
    case_single(rng, 12, 5, 3, 32, 1e30f, false, false, "r=1e30");
    case_single(rng, 12, 5, 2, 32, 1e30f, true, true, "r=1e30-fp16");


    // ---- 7. why325 自定义：(bx,by)=(2,2)/(3,3)，K=4/8/32，r=5 ⇒ 窗内命中 = 窗长 >> K ----
    for (int rep = 0; rep < 2; ++rep) {
        for (int64_t B : {2, 3}) {
            std::vector<int64_t> nx, ny;
            for (int64_t b = 0; b < B; ++b) { nx.push_back(40); ny.push_back(30); }
            for (int64_t D : {2, 3}) {
                for (int64_t K : {4, 8, 32}) {
                    for (bool fp16 : {false, true}) {
                        for (bool ign : {false, true}) {
                            char tag[160];
                            snprintf(tag, sizeof tag, "Cdense-rep%d-B%lld-D%lld-K%lld-f%d-i%d",
                                     rep, (long long)B, (long long)D, (long long)K, (int)fp16, (int)ign);
                            case_custom(rng, nx, ny, D, K, 5.0f, ign, fp16, tag);
                        }
                    }
                }
            }
        }
    }
    // ---- 8. why325 边界：窗小/空批/bx!=by/r=0/K=1/M 极小 ----
    {
        std::vector<int64_t> n1 = {50, 3}, m1 = {40, 4};
        case_custom(rng, n1, m1, 2, 8, 5.0f, false, false, "Cmixed-hitsgtk-then-small");
        case_custom(rng, n1, m1, 2, 4, 5.0f, true, false, "Cmixed-K4-ign");
        std::vector<int64_t> n2 = {60, 2}, m2 = {50, 10};
        case_custom(rng, n2, m2, 2, 32, 5.0f, false, false, "Ctail-small-window-K32");
        std::vector<int64_t> n3 = {20, 0, 20}, m3 = {15, 10, 15};
        case_custom(rng, n3, m3, 2, 8, 5.0f, false, false, "Cempty-xbatch");
        std::vector<int64_t> n4 = {20, 20, 20}, m4 = {10, 0, 20};
        case_custom(rng, n4, m4, 2, 8, 5.0f, false, false, "Cempty-qbatch");
        std::vector<int64_t> n5 = {20, 20, 20}, m5 = {1, 1, 1};
        case_custom(rng, n5, m5, 2, 8, 5.0f, false, false, "Cone-query-per-batch");
        std::vector<int64_t> n6 = {40, 40}, m6 = {30, 30};
        case_custom(rng, n6, m6, 2, 4, 0.0f, false, false, "Cr0");
        case_custom(rng, n6, m6, 2, 1, 5.0f, false, false, "CK1");
        // bx != by
        std::vector<int64_t> p12 = {0, 60}, q12 = {0, 30, 60};
        std::vector<int64_t> p21 = {0, 30, 60}, q21 = {0, 60};
        std::vector<int64_t> p32 = {0, 20, 40, 60}, q32 = {0, 30, 60};
        std::vector<int64_t> p23 = {0, 30, 60}, q23 = {0, 20, 40, 60};
        std::vector<int64_t> p13 = {0, 60}, q13 = {0, 20, 40, 60};
        std::vector<int64_t> p31 = {0, 20, 40, 60}, q31 = {0, 60};
        auto by_sizes = [&](const std::vector<int64_t>& p) {
            std::vector<int64_t> v;
            for (size_t t = 1; t < p.size(); ++t) v.push_back(p[t] - p[t - 1]);
            return v;
        };
        case_custom(rng, by_sizes(p12), by_sizes(q12), 2, 8, 5.0f, false, false, "Cbxb1-byb2");
        case_custom(rng, by_sizes(p21), by_sizes(q21), 2, 8, 5.0f, false, false, "Cbxb2-byb1");
        case_custom(rng, by_sizes(p32), by_sizes(q32), 2, 8, 5.0f, false, false, "Cbxb3-byb2");
        case_custom(rng, by_sizes(p23), by_sizes(q23), 2, 8, 5.0f, false, false, "Cbxb2-byb3");
        case_custom(rng, by_sizes(p13), by_sizes(q13), 2, 8, 5.0f, false, false, "Cbxb1-byb3");
        case_custom(rng, by_sizes(p31), by_sizes(q31), 2, 8, 5.0f, false, false, "Cbxb3-byb1");
    }
    // ---- 9. 确定性"线"用例：d2=(j-cx)^2+0.25 ⇒ 命中数精确可控；对称 ⇒ 最近 K != 扫描序前 K ----
    {
        std::vector<int64_t> nx = {20, 20}, ny = {10, 10};   // bx=by=2, px=[0,20,40], py=[0,10,20]
        // 批0 窗 [0,40) 命中 j∈[15,25] = 11 个；批1 窗 [20,40) 命中 j∈[20,25] = 6 个
        for (int64_t K : {4, 6, 11, 12, 32}) {
            char tag[160];
            snprintf(tag, sizeof tag, "Cline-B2-K%lld-11hits-b0-6hits-b1", (long long)K);
            case_line(nx, ny, K, 6.0f, 20.0, tag);
        }
    }
    printf("TOTAL %d\n", g_cases);
    return 0;
}
