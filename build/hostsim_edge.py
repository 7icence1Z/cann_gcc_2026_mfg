#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v25 边界对拍器（build/ 下的**自有副本**，不改 tools/ 下共享文件）。

与 tools/radius_hostsim.py 的三处差别（都是有意的）：

  1. **驱动修 bug**：旧驱动构造 RadiusCoreArgs 时**从不设置 a.seg**，
     所以 v21/v22/v23 的"批内窗"分支在本地一次都没被执行过（它们的 519/519 是
     "seg 恒 false" 下的读数，等价于 v12 的代码路径）。本脚本设
         a.seg    = c.ign          （与 v25 的 SetTiling 一致：属性为真才切批）
         a.ignSame= c.ign && samexy（与 v25 的 G4 一致：x/y 同一块 GM 才剔除）
         a.r2     = (r > 0) ? r*r : 0  （与 host 的 r>0 判据一致；旧驱动对 r<0 会算出正的 r²）
  2. **双参考**：每个用例同时算「批内窗参考」与「全量窗参考」，并报告两者是否一致。
     只要各 batch 在**空间上分开**（本脚本的所有多批用例都这样造：第 b 批落在
     以 (200b,0,0) 为中心的盒子里，r<=1.1 << 200），两种窗口的期望输出必须逐位相同
     ⇒ 用例本身不夹带"窗口约定"这个争议，只验边界行为。
  3. **只跑边界用例**（不跑 519 个随机用例），所以输出可以逐条对照 docs/robustness-matrix.md。

用法：
    python build/hostsim_edge.py                     # 默认对 ops/radius/v25
    python build/hostsim_edge.py --kernel ops/radius/v12/op_kernel/radius.cpp
    python build/hostsim_edge.py --log build/edge_results.txt
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'


def extract_core(path):
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    if BEGIN not in src or END not in src:
        raise SystemExit('找不到 CORE 段标记: %s' % path)
    return src.split(BEGIN, 1)[1].split(END, 1)[0]


PRELUDE = r'''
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
'''

HALF_REF = r'''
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

HELPER = r'''
static uint16_t half_quant(float v) {
    uint32_t u;
    memcpy(&u, &v, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    int32_t e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    uint32_t m = u & 0x7FFFFFu;
    if (e <= 0) return (uint16_t)s;
    if (e >= 31) return (uint16_t)(s | 0x7C00u);
    uint32_t half_m = m >> 13;
    const uint32_t rem = m & 0x1FFFu;
    if (rem > 0x1000u || (rem == 0x1000u && (half_m & 1u))) ++half_m;
    if (half_m == 0x400u) { half_m = 0; ++e; if (e >= 31) return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | half_m);
}
'''

DRIVER = r'''
// ================= v25 边界对拍驱动 =================
struct CaseIn {
    int64_t D = 2, K = 32, M = 0, N = 0, B = 0;
    float r = 1.0f;
    bool ign = false, fp16 = false, samexy = false;
    int refmode = 1;           // 1 = 用批内窗参考（权威）；0 = 用全量窗参考（窗口敏感用例显式标注）
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
    std::vector<int> bns;      // 要模拟的"核数"
};

static float rd(const CaseIn& c, const std::vector<uint8_t>& buf, int64_t idx, int64_t d) {
    if (c.fp16) {
        const uint16_t* p = (const uint16_t*)buf.data();
        return ref_half(p[idx * c.D + d]);
    }
    const float* p = (const float*)buf.data();
    return p[idx * c.D + d];
}

// win: 0 = 全量窗 [0,N)（w0 参考）  1 = 批内窗 [px[b],px[b+1])（权威规格）
// 剔除：c.ign && c.samexy && j==i（AGENTS §6「ignore_same_index 只在同一点集时剔除」）
static std::vector<int64_t> ref_run(const CaseIn& c, int win) {
    const int64_t E = c.M * c.K;
    std::vector<int64_t> out((size_t)(2 * E), -1);
    if (c.K <= 0 || c.M <= 0) return out;
    const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    const int64_t by = (int64_t)c.py.size() - 1;
    const int64_t bx = (int64_t)c.px.size() - 1;
    for (int64_t b = 0; b < by; ++b) {
        const int64_t yb = c.py[(size_t)b], ye = c.py[(size_t)(b + 1)];
        int64_t xb = 0, xe = c.N;
        if (win == 1) {
            if (b < bx) { xb = c.px[(size_t)b]; xe = c.px[(size_t)(b + 1)]; }
            else { xb = 0; xe = 0; }
        }
        if (xb < 0) xb = 0;
        if (xe > c.N) xe = c.N;
        if (xe < xb) xe = xb;
        for (int64_t i = yb; i < ye; ++i) {
            int64_t cnt = 0;
            if (c.r > 0.0f) {
                for (int64_t j = xb; j < xe; ++j) {
                    float d2 = 0.0f;
                    for (int64_t d = 0; d < c.D; ++d) {
                        const float a = rd(c, c.xbuf, j, d) - rd(c, c.samexy ? c.xbuf : c.ybuf, i, d);
                        d2 = (d == 0) ? (a * a) : (d2 + a * a);
                    }
                    if (!(d2 <= r2)) continue;
                    if (c.ign && c.samexy && j == i) continue;
                    out[(size_t)(i * c.K + cnt)] = i;
                    out[(size_t)(E + i * c.K + cnt)] = j;
                    ++cnt;
                    if (cnt == c.K) break;
                }
            }
            for (int64_t t = cnt; t < c.K; ++t) {
                out[(size_t)(i * c.K + t)] = -1;
                out[(size_t)(E + i * c.K + t)] = -1;
            }
        }
    }
    return out;
}

static int g_fail = 0, g_cases = 0, g_disagree = 0;

template <int DD, bool FP16>
static void run_kernel(const CaseIn& c, std::vector<int64_t>& out, int64_t bn) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);
    // 未写哨兵取一个**合法输出不可能出现**的值：合法值只有 -1 或 [0, N) 的下标。
    // （早先用 777 会与"第 777 号查询"的 i 值撞车，造成假阳性。）
    const int64_t UNWRITTEN = -987654321;
    out.assign((size_t)(2 * E), UNWRITTEN);
    __gm__ uint8_t* xp = (__gm__ uint8_t*)c.xbuf.data();
    __gm__ uint8_t* yp = c.samexy ? xp : (__gm__ uint8_t*)c.ybuf.data();
    __gm__ int64_t* px = (__gm__ int64_t*)c.px.data();
    __gm__ int64_t* py = (__gm__ int64_t*)c.py.data();
    __gm__ int64_t* o0 = big.data() + PAD;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M; a.k = c.K; a.by = (int64_t)c.py.size() - 1; a.bx = (int64_t)c.px.size() - 1;
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) continue;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign && c.samexy;
        a.seg = c.ign;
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
    // 未写哨兵：命中 0 个的查询也必须把整段 K 槽写成 (-1,-1)，否则这里会报
    {
        int64_t n777 = 0;
        for (int64_t t = 0; t < 2 * E; ++t) {
            if (big[(size_t)(PAD + t)] == UNWRITTEN) ++n777;
        }
        if (n777) {
            printf("UNWRITTEN 漏写 %lld 个槽位 E=%lld bn=%lld (前几个 t: ", (long long)n777,
                   (long long)E, (long long)bn);
            int shown = 0;
            for (int64_t t = 0; t < 2 * E && shown < 6; ++t) {
                if (big[(size_t)(PAD + t)] == UNWRITTEN) { printf("%lld ", (long long)t); ++shown; }
            }
            printf(")\n");
            ++g_fail;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) out[(size_t)t] = big[(size_t)(PAD + t)];
}

static bool same_vec(const std::vector<int64_t>& a, const std::vector<int64_t>& b) {
    if (a.size() != b.size()) return false;
    for (size_t t = 0; t < a.size(); ++t) if (a[t] != b[t]) return false;
    return true;
}

static void report(const CaseIn& c, const char* tag, const char* note) {
    ++g_cases;
    const std::vector<int64_t> wantB = ref_run(c, 1);   // 权威：批内窗
    const std::vector<int64_t> wantF = ref_run(c, 0);   // 实验：全量窗
    const std::vector<int64_t>& want = (c.refmode == 0) ? wantF : wantB;
    const bool agree = same_vec(wantB, wantF);
    if (!agree) ++g_disagree;
    int bad = 0;
    for (int bn : c.bns) {
        std::vector<int64_t> got;
        if (c.D == 3) {
            if (c.fp16) run_kernel<3, true>(c, got, bn); else run_kernel<3, false>(c, got, bn);
        } else {
            if (c.fp16) run_kernel<2, true>(c, got, bn); else run_kernel<2, false>(c, got, bn);
        }
        if (!same_vec(got, want)) {
            ++bad;
            const int64_t E = c.M * c.K;
            for (size_t t = 0; t < want.size(); ++t) {
                if (got[t] != want[t]) {
                    printf("FAIL[%s] bn=%lld row=%zu slot=%zu (query %zu kth %zu) got %lld want %lld\n",
                           tag, (long long)bn, t / (size_t)E, t % (size_t)E,
                           (t % (size_t)E) / (size_t)c.K, (t % (size_t)E) % (size_t)c.K,
                           (long long)got[t], (long long)want[t]);
                    break;
                }
            }
        }
    }
    if (bad) ++g_fail;
    printf("[%s] %-22s D=%lld%s K=%lld r=%-7g ign=%d fp16=%d N=%lld M=%lld B=%lld %s%s%s\n",
           bad ? "FAIL" : " OK ", tag, (long long)c.D, c.fp16 ? "h" : "", (long long)c.K,
           (double)c.r, (int)c.ign, (int)c.fp16, (long long)c.N, (long long)c.M, (long long)c.B,
           agree ? "refs=agree " : "refs=DIFFER ",
           c.refmode == 0 ? "ref=full " : "ref=batch", note);
}

// ---------- 造数据：第 b 批落在以 (200b,0,0) 为中心的盒子里（批间距离 >> r） ----------
// 注意：x 的批数（Bx）与 y 的批数（By）可以不同，两边的 b 也各按自己的批号取盒子。
// 对 Bx!=By 的用例，多出来的那侧批号只影响"没有配对批"的 y 批（窗口为空）或"没人查"的 x 批。
static void fill_boxes(CaseIn& c, std::mt19937& rng) {
    std::uniform_real_distribution<double> u(-1.0, 1.0);
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;
    if (c.fp16) {
        c.xbuf.assign((size_t)c.N * c.D * 2, 0);
        c.ybuf.assign((size_t)c.M * c.D * 2, 0);
        uint16_t* xh = (uint16_t*)c.xbuf.data();
        uint16_t* yh = (uint16_t*)c.ybuf.data();
        for (int64_t b = 0; b < bx; ++b) {
            for (int64_t j = c.px[(size_t)b]; j < c.px[(size_t)(b + 1)]; ++j)
                for (int64_t d = 0; d < c.D; ++d) {
                    const double v = (d == 0 ? 200.0 * b : 0.0) + u(rng);
                    xh[j * c.D + d] = half_quant((float)v);
                }
        }
        for (int64_t b = 0; b < by; ++b) {
            for (int64_t i = c.py[(size_t)b]; i < c.py[(size_t)(b + 1)]; ++i)
                for (int64_t d = 0; d < c.D; ++d) {
                    const double v = (d == 0 ? 200.0 * b : 0.0) + u(rng);
                    yh[i * c.D + d] = half_quant((float)v);
                }
        }
    } else {
        c.xbuf.assign((size_t)c.N * c.D * 4, 0);
        c.ybuf.assign((size_t)c.M * c.D * 4, 0);
        float* xf = (float*)c.xbuf.data();
        float* yf = (float*)c.ybuf.data();
        for (int64_t b = 0; b < bx; ++b) {
            for (int64_t j = c.px[(size_t)b]; j < c.px[(size_t)(b + 1)]; ++j)
                for (int64_t d = 0; d < c.D; ++d) {
                    const double v = (d == 0 ? 200.0 * b : 0.0) + u(rng);
                    xf[j * c.D + d] = (float)v;
                }
        }
        for (int64_t b = 0; b < by; ++b) {
            for (int64_t i = c.py[(size_t)b]; i < c.py[(size_t)(b + 1)]; ++i)
                for (int64_t d = 0; d < c.D; ++d) {
                    const double v = (d == 0 ? 200.0 * b : 0.0) + u(rng);
                    yf[i * c.D + d] = (float)v;
                }
        }
    }
}

static CaseIn mk(std::mt19937& rng, std::vector<int64_t> nx, std::vector<int64_t> ny,
                 int64_t D, int64_t K, float r, bool ign, bool fp16, bool samexy,
                 const char* tag, std::vector<int> bns) {
    CaseIn c;
    c.D = D; c.K = K; c.r = r; c.ign = ign; c.fp16 = fp16; c.samexy = samexy;
    c.B = (int64_t)nx.size();
    c.bns = bns;
    c.px.push_back(0); c.py.push_back(0);
    for (auto v : nx) c.px.push_back(c.px.back() + v);
    if (samexy) {
        c.py = c.px;                    // 同一块 GM ⇒ 批结构必须一致
        c.M = c.N = c.px.back();
    } else {
        for (auto v : ny) c.py.push_back(c.py.back() + v);
        c.N = c.px.back(); c.M = c.py.back();
    }
    c.B = (int64_t)c.py.size() - 1;   // B 一律取 y 的批数（只有 y 的批里才有查询）
    fill_boxes(c, rng);
    return c;
}

// G5 专项：k=0 时 RadiusScanQuery 必须在写任何东西之前返回（传 nullptr 也不炸）
static void test_k0_null_out() {
    const int64_t before = g_fail;
    RadiusScanQuery<2, false>(0, 0, 10, nullptr, 0.f, 0.f, 0.f, 1.0f, 0, false, nullptr, nullptr);
    RadiusScanQuery<3, true>(0, 0, 10, nullptr, 0.f, 0.f, 0.f, 1.0f, 0, false, nullptr, nullptr);
    ++g_cases;
    printf("[%s] %-22s k=0 且 o0/o1=nullptr 时无写入、无崩溃\n",
           g_fail == before ? " OK " : "FAIL", "G5-k0-null-out");
}

int main() {
    setvbuf(stdout, NULL, _IONBF, 0);
    std::mt19937 rng(20261116u);
    const std::vector<int> b4 = {1, 3, 7, 40};
    const std::vector<int> b2 = {1, 40};

    test_k0_null_out();

    // ---------- 1. D=2 只读 2 个分量（"第三分量陷阱"） ----------
    {
        // x = [[0,0],[100,100],[0.5,0.5],[200,200]]，y = [[0,0]]，r=1
        // 期望 out = (0,0),(0,2),(-1,-1),(-1,-1)
        // 若 kernel 按 D=3 读第 3 个分量，j=0 的第 3 分量会读到 x[1].x0=100 ⇒ d2=10000 ⇒ 漏命中。
        CaseIn c;
        c.D = 2; c.K = 4; c.M = 1; c.N = 4; c.B = 1; c.r = 1.0f;
        c.bns = b4;
        c.px = {0, 4}; c.py = {0, 1};
        float xf[8] = {0.f, 0.f, 100.f, 100.f, 0.5f, 0.5f, 200.f, 200.f};
        float yf[2] = {0.f, 0.f};
        c.xbuf.assign((uint8_t*)xf, (uint8_t*)xf + sizeof(xf));
        c.ybuf.assign((uint8_t*)yf, (uint8_t*)yf + sizeof(yf));
        report(c, "D2-no-third-comp", "  (读第3分量必错)");
    }

    // ---------- 2. fp16：行长 D*2 = 4 B / 6 B（不是 32 B 的整数倍） ----------
    for (int64_t D : {2, 3}) {
        for (int64_t K : {1, 4, 65}) {
            report(mk(rng, {9}, {5}, D, K, 1.0f, false, true, false, "fp16-rowstride", b4),
                   D == 2 ? "fp16-D2" : "fp16-D3", "  (行长4B/6B)");
        }
    }

    // ---------- 3. 空 batch（首/中/尾），含 Bx=By / Bx!=By ----------
    report(mk(rng, {0, 3, 0, 2}, {2, 0, 3, 0}, 2, 4, 1.0f, false, false, false, "empty-mid", b4), "empty-mid", "");
    report(mk(rng, {0, 0, 2, 0}, {0, 2, 0, 0}, 2, 4, 1.0f, true, false, false, "empty-lead-trail", b4), "empty-lead-trail", "");
    report(mk(rng, {2, 3}, {1, 1, 2}, 2, 4, 1.0f, false, false, false, "bx2-by3", b4), "bx-ne-by(a)", "");
    report(mk(rng, {1, 2, 2}, {2, 1}, 3, 4, 1.0f, true, false, false, "bx3-by2", b4), "bx-ne-by(b)", "");
    report(mk(rng, {0, 0, 0}, {3}, 2, 4, 1.0f, false, false, false, "all-empty-x", b4), "all-empty-x", "  (N=0)");
    report(mk(rng, {5}, {0}, 2, 4, 1.0f, false, false, false, "all-empty-y", b4), "all-empty-y", "  (M=0)");
    report(mk(rng, {3, 0, 4}, {0, 2, 3}, 2, 4, 1.0f, true, true, false, "empty-fp16", b4), "empty-fp16", "");

    // ---------- 4. r = 0 / r < 0 / r 极大 / r 极小 ----------
    // 单批 ⇒ 批内窗与全量窗完全相同，参考无争议。
    for (float r : {0.0f, -1.0f, -1e-9f, 1e30f, 1e-30f}) {
        report(mk(rng, {7}, {5}, 3, 64, r, false, false, false, "r-edge", b4), "r-edge", "");
    }
    // 显式标注的「窗口敏感」用例：多批 + r=1e30（任何跨批点对都命中）。
    //   v25 在 ign=false 时走全量窗 ⇒ 与 ref=full 一致（这也是 v12 线上用例 1 的语义）。
    {
        CaseIn c = mk(rng, {3, 0, 4}, {2, 3}, 2, 4, 1e30f, false, false, false, "r1e30-multi", b4);
        c.refmode = 0;
        report(c, "r=1e30 多批(敏感)", "  (ign=0 ⇒ 全量窗，golden 见用例1)");
    }
    report(mk(rng, {0, 6}, {4, 0}, 2, 1, 0.0f, true, true, true, "r0-samexy", b4), "r0-samexy", "");

    // ---------- 5. K = 1 / 64 / 65 / 1024，以及 M*K 逼近 4e6 ----------
    for (int64_t K : {1, 64, 65, 1024}) {
        report(mk(rng, {37}, {5}, 2, K, 3.0f, false, false, false, "k-bound", b4), "K-boundary", "");
    }
    // K=32 且"某条查询命中 0 个"：r 远小于点间距 ⇒ 全部 (-1,-1)，必须整段写满 32 槽
    report(mk(rng, {9}, {50}, 2, 32, 0.01f, false, false, false, "zero-hit", b4), "K=32 零命中", "  (全 -1)");
    // 零命中 + bx!=by + 空 batch 三件事同时发生（lead 点名要的组合）
    report(mk(rng, {0, 5, 3}, {2, 0, 4}, 3, 32, 0.01f, true, false, false, "zero-hit-bxneby", b4),
           "K=32 零命中+bx≠by+空批", "");
    report(mk(rng, {0, 6, 0, 5}, {3, 0, 3}, 2, 32, 1.0f, true, true, false, "mix-bxneby-fp16", b4),
           "K=32 混合+bx≠by+fp16", "");
    // M*K = 4e6：填充路径（r=0 ⇒ 一个命中都没有，全部走 (-1,-1)）
    {
        CaseIn c = mk(rng, {4}, {1000000}, 2, 4, 0.0f, false, false, false, "mk4e6-fill", b2);
        report(c, "M*K=4e6-fill", "  (8e6 次 int64 写)");
    }
    // M*K = 4e6：近饱和路径（每查询命中 8 个，K=1000 ⇒ 还要补 992 个 -1）
    report(mk(rng, {8}, {4000}, 3, 1000, 1e30f, false, true, false, "mk4e6-sat", b2), "M*K=4e6-sat", "");

    // ---------- 6. M=1 / N=1 / N>>M / M>>N / Bx=By=1 ----------
    report(mk(rng, {7}, {1}, 2, 4, 1.0f, false, false, false, "M1", b4), "M=1", "");
    report(mk(rng, {1}, {50}, 3, 4, 1e30f, false, false, false, "N1", b4), "N=1", "");
    report(mk(rng, {100000}, {2}, 2, 8, 0.001f, false, false, false, "NggM", b2), "N>>M", "");
    report(mk(rng, {2}, {100000}, 2, 1, 1e30f, false, false, false, "MggN", b2), "M>>N", "");
    report(mk(rng, {5}, {5}, 2, 4, 1.0f, false, false, false, "B1", b4), "Bx=By=1", "");

    // ---------- 7. x 与 y 是同一块显存（ignore_same_index 的正常用法） ----------
    // 同一块 GM：剔除 j==i，且切批（v25 的 seg 分支第一次被真正跑到）
    report(mk(rng, {10}, {}, 2, 8, 1e30f, true, false, true, "samexy", b4), "x==y D2", "  (剔除 j==i)");
    report(mk(rng, {6, 0, 5}, {}, 3, 65, 1e30f, true, true, true, "samexy-multi", b4), "x==y D3 fp16 多批", "");
    report(mk(rng, {4, 3}, {}, 2, 4, 1.0f, false, false, true, "samexy-noign", b4), "x==y ign=false", "");
    // 不同 GM 但数值相同 ⇒ v25 **不剔除**（G4 指针相等守卫）。参考按"不剔除"算。
    {
        CaseIn c = mk(rng, {5}, {5}, 2, 8, 1e30f, true, false, false, "xy-distinct", b4);
        report(c, "x!=y 同值 ign=true", "  (按契约不剔除)");
        // 若"一律剔除"会差多少：只报数，不改判据
        CaseIn c2 = c; c2.samexy = true;
        const std::vector<int64_t> rem = ref_run(c2, 1);
        const std::vector<int64_t> norem = ref_run(c, 1);
        size_t diff = 0;
        for (size_t t = 0; t < rem.size(); ++t) if (rem[t] != norem[t]) ++diff;
        printf("       说明：x!=y 且 ign=true 时，「一律剔除」与「不剔除」相差 %zu 个元素\n", diff);
    }

    // ---------- 8. 多核切分（dump 每核区间，用 Python 侧校验并集/不重叠） ----------
    printf("\n多核切分（q0=m*bid/bn）：\n");
    for (int64_t m : {1, 2, 3, 39, 40, 41, 75, 1000000}) {
        for (int64_t bn : {1, 3, 7, 40}) {
            if (m == 1000000 && bn == 7) { }
            const int64_t real_bn = (m > 0 && m < bn) ? m : bn;
            int64_t sum = 0, prev_end = 0;
            bool okp = true;
            for (int64_t bid = 0; bid < real_bn; ++bid) {
                const int64_t q0 = m * bid / real_bn;
                const int64_t q1 = m * (bid + 1) / real_bn;
                if (q0 != prev_end || q0 > q1) okp = false;
                sum += (q1 - q0);
                prev_end = q1;
            }
            if (prev_end != m || sum != m) okp = false;
            if (!okp) ++g_fail;
            printf("  [%s] m=%-8lld bn=%-3lld 实开=%-3lld 覆盖和=%lld/=%lld\n",
                   okp ? " OK " : "FAIL", (long long)m, (long long)bn, (long long)real_bn,
                   (long long)sum, (long long)m);
        }
    }

    printf("\nEDGE %d 用例, %d 处不一致 | 双参考分歧 %d 例\n", g_cases, g_fail, g_disagree);
    return g_fail == 0 ? 0 : 1;
}
'''


def main():
    try:
        sys.stdout.reconfigure(errors='replace')   # 控制台是 GBK 时别因为箭头字符崩掉
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default=os.path.join(ROOT, 'ops', 'radius', 'v25', 'op_kernel', 'radius.cpp'))
    ap.add_argument('--log', default=None)
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()

    os.makedirs(HERE, exist_ok=True)
    src = os.path.join(HERE, 'radius_edge.cpp')
    exe = os.path.join(HERE, 'radius_edge.exe')
    core = extract_core(a.kernel)
    with open(src, 'w', encoding='utf-8') as f:
        f.write(PRELUDE + HELPER + HALF_REF + core + DRIVER)
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, src],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败:\n' + p.stderr[:6000])
        return 2
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (r.stdout or '') + (('stderr:\n' + r.stderr) if r.stderr.strip() else '')
    print(out)
    if a.log:
        with open(a.log, 'w', encoding='utf-8') as f:
            f.write(out)
        print('已写入 %s' % a.log)
    if not a.keep:
        for f_ in (src, exe):
            try:
                os.remove(f_)
            except OSError:
                pass
    return 0 if r.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
