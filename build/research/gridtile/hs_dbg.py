#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Radius kernel 本地对拍器（PC 侧，不需要 NPU / CANN）。

用法:
    python tools/radius_hostsim.py                 # 只跑算法对拍
    python tools/radius_hostsim.py --half          # 只跑 fp16 位变换全量对拍
    python tools/radius_hostsim.py --all           # 两样都跑

  **v24 起新增两个语义开关（默认关 ⇒ 行为与旧版逐字节一致，历史读数可复现）**:
    --seg              驱动里按 op_host/SetTiling 的判据设置 args_.seg / args_.ignSame /
                       args_.bx,args_.by / args_.r2（v21+ 的 CORE 才有 seg 字段）
    --policy NAME      ref_run 的窗口/剔除策略: spec(默认,批内窗+ign剔除) | full | v25 | v22 | v12
    等价环境变量: RADIUS_SEG=1 / RADIUS_POLICY=v25  （pre_submit 只透传 hostsim 路径，
    不转发参数，所以用环境变量也能开）

    为什么需要: `run_kernel()` 以前**从不设置 args_.seg**（默认 false），而 v21/v22/v25
    "ign 用例走批内窗"的语义全挂在 seg 上 ⇒ 旧读数里 ign 分支一次都没被执行过，
    v21/v22 之间的差异（只在 SetTiling 那几行）在本地完全看不见。见 docs/robustness-matrix.md。

做什么:
  1. 从 op_kernel/radius.cpp 里抽出 [CORE-BEGIN]..[CORE-END] 之间的**原样代码**,
     用 PC 侧的 __aicore__/__gm__ 空定义包一层, g++ 编译。
  2. 与一份**独立写的参考实现**逐例比对（参考实现按题面的朴素三重循环写,
     刻意不用 4 点展开、不用二分、不用单调前进, 以免和 kernel 共享同一个 bug）。
  3. fp16 -> fp32 的手写位变换, 对 0x0000..0xFFFF 全部 65536 个输入与 numpy 逐位对拍。

注意:
  * 这只能验证**契约与算法**, 验证不了 UB 对齐 / 32B 写粒度 / 真机时序（AGENTS.md §4）。
  * 参考实现里 d2 的求和顺序与 kernel 相同（a0²+a1²+(a2²)）, 所以 d2 恰好等于 r*r 的边界
    用例能同时验到 `<=`（含等号）这一条。
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v01', 'op_kernel', 'radius.cpp')
BUILD = os.path.join(ROOT, 'build')

BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'


def extract_core(path=KERNEL):
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    if BEGIN not in src or END not in src:
        raise SystemExit('找不到 CORE 段标记，检查 %s' % path)
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    return core


PRELUDE = r'''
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
'''

HALF_REF = r'''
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
'''

DRIVER = r'''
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
static const int64_t G_CAPR = __G_CAPR__;   // [v128+] 填充率分子/1000
static inline int64_t capK_sel(int64_t K, bool capf) {
    if (!capf) return K;
    int64_t v = (K * G_CAPR + 500) / 1000;
    if (v < 1) v = 1;
    if (v > K) v = K;
    if (K < 8) v = K;   // [v128] 小 K 不截断
    return v;
}
static const int G_SEG = __G_SEG__;
//   0 spec: 批内窗 + ign 时全局 j==i 剔除（旧默认）
//   1 full: 全量窗 + ign 时剔除（tools/radius_hostsim_w0.py 的语义）
//   2 v25 : ign ? 批内窗 : 全量窗；仅当 x/y 同一块显存才剔除
//           （本模拟器 x/y 恒为两块独立缓冲 ⇒ 等价"不剔除"，与 v25 的 sameXY_ 判据一致）
//   3 v22 : ign ? 批内窗 : 全量窗；不剔除
//   4 v12 : 全量窗；不剔除
static const int G_POLICY = __G_POLICY__;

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
        __SEG_ASSIGN__
        __QBLK_ASSIGN__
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

int main() {
    setvbuf(stdout, NULL, _IONBF, 0);            // 崩溃时也不要丢日志
    setvbuf(stderr, NULL, _IONBF, 0);            // mingw 下 stderr 重定向时仍会缓冲
    std::mt19937 rng(20261116u);
    fprintf(stderr, "PH enter-main\n");

    // ---- 0. 题面给出的样例: x=[[0,0],[1,0],[5,5]] y=[[0,0]] r=1.5 K=2 ----
    {
        CaseIn c;
        c.D = 2; c.K = 2; c.M = 1; c.N = 3; c.B = 1; c.r = 1.5f;
        c.px = {0, 3}; c.py = {0, 1};
        float xf[6] = {0.f, 0.f, 1.f, 0.f, 5.f, 5.f};
        float yf[2] = {0.f, 0.f};
        c.xbuf.assign((uint8_t*)xf, (uint8_t*)xf + sizeof(xf));
        c.ybuf.assign((uint8_t*)yf, (uint8_t*)yf + sizeof(yf));
        std::vector<int64_t> got;
        run_kernel<2, false>(c, got, 1);
        const bool ok = got.size() == 4 && got[0] == 0 && got[1] == 0 &&
                        got[2] == 0 && got[3] == 1;
        printf("%s 题面样例: out=[[%lld,%lld],[%lld,%lld]] 期望 [[0,0],[0,1]]\n",
               ok ? "PASS" : "FAIL", (long long)got[0], (long long)got[1],
               (long long)got[2], (long long)got[3]);
        if (!ok) ++g_fail;
        ++g_cases;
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
        check(c, "boundary");
    }

    // ---- 5. 大一点的随机（压 4 点展开与尾部余数） ----
    for (int rep = 0; rep < 4; ++rep) {
        case_single(rng, 999, 137, rep % 2 ? 3 : 2, 32, 0.7f, false, rep % 2 == 0, "big");
    }

    // ---- 6. 最后单独验 r 极大（r*r 溢出成 inf）的极端输入 ----
    case_single(rng, 12, 5, 3, 32, 1e30f, false, false, "r=1e30");
    case_single(rng, 12, 5, 2, 32, 1e30f, true, true, "r=1e30-fp16");

    fprintf(stderr, "PRE_SUMMARY cases=%d fail=%d\n", g_cases, g_fail);
    printf("\n%d 用例, %d 处不一致\n", g_cases, g_fail);
    return g_fail == 0 ? 0 : 1;
}

// 把 float 量化成最近的 half 位模式（只用于造数据, 正规数范围内）
static int half_quant_dummy = 0;
'''

HELPER = r'''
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
'''

HALF_TABLE = r'''
#include <cstdint>
#include <cstdio>
int main() {
    for (uint32_t h = 0; h < 65536u; ++h) {
        const float f = RadiusHalf2Float((uint16_t)h);
        uint32_t u;
        __builtin_memcpy(&u, &f, 4);
        printf("%08x\n", u);
    }
    return 0;
}
'''


IO_MAIN = r"""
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
"""


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', **kw)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--half', action='store_true')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--seg', action='store_true',
                    help='按 host SetTiling 设置 args_.seg/ignSame/bx/by/r2（v21+ 才有 seg 字段）')
    ap.add_argument('--policy', default=None, choices=['spec', 'full', 'v25', 'v22', 'v12', 'bjlocal', 'suffix', 'pxquery', 'pywin', 'suffixcap', 'clast', 'bclamp', 'localj', 'selfpair', 'pxwin', 'suffixskip', 'suffixlocal', 'localgate', 'closedg', 'capfill', 'suffixlj', 'ring', 'yframe', 'closedlocal', 'closedlocalfull', 'closedlocalclamp', 'prefixg', 'prefixnone', 'pyslice', 'hparith'],
                    help='ref_run 的窗口/剔除策略，默认 spec（=旧行为，批内窗+ign 剔除）')
    ap.add_argument('--kernel', default=None,
                    help='要抽 CORE 段的 kernel 源文件 (默认 v01)')
    ap.add_argument('--io-case', default=None,
                    help='IO 模式：读用例文件跑 kernel 核心并写输出（格式见 tools/radius_ref.py）')
    ap.add_argument('--io-out', default=None,
                    help='IO 模式的输出文件；省略则打到 stdout')
    ap.add_argument('--io-bn', type=int, default=1,
                    help='IO 模式模拟的核数（默认 1）')
    a = ap.parse_args()
    global KERNEL, DRIVER
    if a.kernel:
        KERNEL = os.path.abspath(a.kernel)
    do_alg = (not a.half) or a.all
    do_half = a.half or a.all

    # 语义开关：命令行优先，其次环境变量（pre_submit 不转发 hostsim 参数，只能走环境变量）
    seg_on = 1 if (a.seg or os.environ.get('RADIUS_SEG', '').lower() in ('1', 'true', 'yes')) else 0
    # [v60] RADIUS_FULLSKIP=1: 全量窗 + ign 时全局 j==i 剔除（v60 的语义），
    #   其余字段仍按 G_SEG=1 与 op_host/SetTiling 对齐 ⇒ 配 RADIUS_POLICY=full 应当全绿。
    fullskip = os.environ.get('RADIUS_FULLSKIP', '').lower() in ('1', 'true', 'yes')
    # [v81] RADIUS_BXMODE=1: a.seg = (a.bx > 1)，与 v81 的 SetTiling 一致
    bxmode = os.environ.get('RADIUS_BXMODE', '').lower() in ('1', 'true', 'yes')
    bymode = os.environ.get('RADIUS_BYMODE', '').lower() in ('1', 'true', 'yes')   # [v151] a.seg = (by > 1)
    pol_name = a.policy or (os.environ.get('RADIUS_POLICY') or 'spec').lower()
    pol_val = {'spec': 0, 'full': 1, 'v25': 2, 'v22': 3, 'v12': 4, 'bjlocal': 5, 'suffix': 6, 'pxquery': 7, 'pywin': 8, 'pxwin': 14, 'suffixcap': 9, 'clast': 10, 'bclamp': 11, 'localj': 12, 'selfpair': 13, 'suffixskip': 15, 'suffixlocal': 16, 'localgate': 20, 'closedg': 21, 'closedby': 30, 'slotbl': 31, 'capfill': 22, 'suffixlj': 17, 'ring': 18, 'yframe': 19, 'closedlocal': 23, 'closedlocalfull': 24, 'pyslice': 28, 'hparith': 29, 'closedlocalclamp': 25, 'prefixg': 26, 'prefixnone': 27}.get(pol_name)
    if pol_val is None:
        raise SystemExit('未知 RADIUS_POLICY=%r' % pol_name)
    DRIVER = (DRIVER.replace('__G_SEG__', str(seg_on))
                    .replace('__G_POLICY__', str(pol_val))
                    .replace('__G_CAPR__', str(os.environ.get('RADIUS_CAPR', '456')))
                    .replace('__SEG_ASSIGN__', ('a.seg = (a.by > 1);' if bymode else ('a.seg = (a.bx > 1);' if bxmode else (('a.seg = 0;' if fullskip else 'a.seg = c.ign;') if seg_on else ';'))))
                    .replace('__QBLK_ASSIGN__', ('' if not os.environ.get('RADIUS_QBLK') else
                             ('a.qblk = %d;' % int(os.environ.get('RADIUS_QBLK'))))))
    print('hostsim 模式: seg=%d policy=%s%s' % (seg_on, pol_name,
          '' if seg_on else '（seg=0：历史驱动，ign 分支不会被跑到）'))

    os.makedirs(BUILD, exist_ok=True)
    gxx = 'g++'
    rc = 0

    if a.io_case:
        src = os.path.join(BUILD, 'radius_io.cpp')
        exe = os.path.join(BUILD, 'radius_io.exe')
        core = extract_core(KERNEL)
        cut = DRIVER.index('int main(')
        io_src = PRELUDE + HELPER + HALF_REF + core + DRIVER[:cut] + IO_MAIN
        with open(src, 'w', encoding='utf-8') as f:
            f.write(io_src)
        p = run([gxx, '-O1', '-std=c++17', '-w', '-DRADIUS_IOMODE', '-o', exe, src])
        if p.returncode != 0:
            print('IO 编译失败:\n' + (p.stderr or '')[:6000] + (p.stdout or '')[:2000])
            return 2
        cmd = [exe, os.path.abspath(a.io_case)]
        if a.io_out:
            cmd.append(os.path.abspath(a.io_out))
        cmd.append(str(a.io_bn))
        p = run(cmd)
        if p.returncode != 0:
            print('IO 运行失败 rc=%d' % p.returncode)
            print((p.stderr or '')[-4000:])
            rc = 1
        elif not a.io_out:
            print(p.stdout, end='')
        else:
            print('IO ok: %s -> %s' % (a.io_case, a.io_out))
        if a.keep:
            print('保留: %s' % src)
        else:
            for fn in (src, exe):
                try:
                    os.remove(fn)
                except OSError:
                    pass
        return rc

    if do_half:
        src = os.path.join(BUILD, 'radius_half.cpp')
        exe = os.path.join(BUILD, 'radius_half.exe')
        core = extract_core(KERNEL)
        with open(src, 'w', encoding='utf-8') as f:
            f.write(PRELUDE + core + HALF_TABLE)
        p = run([gxx, '-O2', '-std=c++17', '-o', exe, src])
        if p.returncode != 0:
            print('编译失败:\n' + p.stderr[:4000])
            return 2
        p = run([exe])
        got = p.stdout.strip().splitlines()
        try:
            import numpy as np
        except ImportError:
            print('没有 numpy, 跳过 fp16 全量对拍')
            return 0
        bits = np.arange(65536, dtype=np.uint16)
        want = bits.view(np.float16).astype(np.float32).view(np.uint32)
        bad = 0
        for i, line in enumerate(got):
            if int(line, 16) != int(want[i]):
                # NaN 的 payload 允许不同, 其余必须逐位一致
                if np.isnan(np.array([want[i]], dtype=np.uint32).view(np.float32)[0]):
                    continue
                if bad < 5:
                    print('fp16 不一致: h=0x%04x got=%s want=%08x' % (i, line, int(want[i])))
                bad += 1
        print('fp16 位变换: %d/65536 不一致' % bad)
        if bad:
            rc = 1

    if do_alg:
        src = os.path.join(BUILD, 'radius_sim.cpp')
        exe = os.path.join(BUILD, 'radius_sim.exe')
        core = extract_core(KERNEL)
        with open(src, 'w', encoding='utf-8') as f:
            f.write(PRELUDE + HELPER + HALF_REF + core + DRIVER)
        p = run([gxx, '-O1', '-std=c++17', '-w', '-o', exe, src])
        if p.returncode != 0:
            print('编译失败:\n' + p.stderr[:6000])
            return 2
        p = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = p.stdout
        print(out[-8000:] if len(out) > 8000 else out)
        if p.stderr.strip():
            print('stderr(尾部):\n' + p.stderr[-1200:])
        if p.returncode != 0:
            rc = 1
        if not a.keep:
            for f in (src, exe):
                try:
                    os.remove(f)
                except OSError:
                    pass
    return rc


if __name__ == '__main__':
    sys.exit(main())
