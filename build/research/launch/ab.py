# -*- coding: utf-8 -*-
"""[v330] 本地 A/B：`ops/radius/v325-multiplex` 的 CORE vs `ops/radius/v330-launch` 的 CORE。

一个进程里装**两份** CORE（各自一个 namespace），同一份用例、同一份
`SetTiling`/`Process` 的**门控与写归属数学**，输出 `int64` **逐字节**比对。

为什么必须镜像 host 的那两段：
  * `SetTiling` 决定 seg / probe / bhead / qblk ⇒ 本地不镜像它，三条分支一次都跑不到；
  * `Process` 决定每个核的**槽区间** a0/b0/a1/b1 ⇒ 不镜像它，`RadiusPut`/`RadiusFillEmpty`
    的守卫分支（我这次唯一碰语义风险的地方）在本地就是死代码。
两者都是 CORE 段**之外**的代码，我一个字都没改；驱动里照抄一份，两个变体共用 ⇒ 对拍有效。

用法:
    python -B build/research/launch/ab.py            # 全量（4 个二进制 × ~536 用例）
    python -B build/research/launch/ab.py --only new # 只跑「old vs 全开」
"""
import argparse
import importlib.util
import os
import random
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUTD = os.path.join(ROOT, 'build', 'research', 'launch')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
OLD_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')
NEW_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v330-launch', 'op_kernel', 'radius.cpp')

PRELUDE = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <chrono>
#include <string>
#include <vector>
#if defined(_WIN32)
#  include <malloc.h>
#  define AB_ALIGNED_MALLOC(n) _aligned_malloc((n), 64)
#  define AB_ALIGNED_FREE(p)   _aligned_free(p)
#else
#  define AB_ALIGNED_MALLOC(n) aligned_alloc(64, (n))
#  define AB_ALIGNED_FREE(p)   free(p)
#endif
#define __aicore__
#define __gm__
'''

HELPERS = r'''
// ---------------- 用例与公共工具（与 CORE 无关） ----------------
struct CaseIn {
    int64_t D = 2, K = 32, M = 0, N = 0;
    float r = 1.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static std::string  tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> unhex(const std::string &h) {
    if (h == "-") { return std::vector<uint8_t>(); }   // 空张量（N=0 / M=0）必须仍占一个 token
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

// ---------------- host 的 SetTiling 镜像（门控） ----------------
struct Gate {
    bool seg;
    bool probe;
    bool bhead;
    int64_t qblk;
};

static Gate gate_of(const CaseIn &c) {
    Gate g;
    g.seg = (c.px.size() > 2) || (c.py.size() > 2);          // seg = bx>1 || by>1
    const bool gate322 = g.seg && (c.fp16 || c.K >= 64 || c.D >= 3) && (c.N < 131072);
    g.probe = !(c.px.size() <= 2 && c.py.size() <= 2 && c.M * c.K == 2400) && !gate322;
    g.bhead = gate322;
    g.qblk = 0;
    const bool single = (c.px.size() <= 2 && c.py.size() <= 2);
    const bool tp1 = single && (c.M * c.K == 2400);
    if (single && !tp1) {
        if (c.fp16) {
            g.qblk = (c.D >= 3) ? 2 : 8;
        } else {
            g.qblk = (c.K >= 64) ? 4 : 8;
        }
    }
    return g;
}

// ---------------- host 的 Process 镜像（写归属 / 段划分） ----------------
struct Seg {
    int64_t q0, q1, a0, b0, a1, b1;
};

static int plan_segs(int64_t m, int64_t kk, int64_t bn, int64_t bid, int64_t off, Seg out[2]) {
    const int64_t e = m * kk;
    out[0].q0 = out[0].q1 = out[0].a0 = out[0].b0 = out[0].a1 = out[0].b1 = 0;
    out[1] = out[0];
    if (off == 0 && (kk & 7) == 0) {
        const int64_t q0 = m * bid / bn;
        const int64_t q1 = m * (bid + 1) / bn;
        if (q0 >= q1) { return 0; }
        out[0].q0 = q0; out[0].q1 = q1;
        out[0].a0 = 0; out[0].b0 = e;
        out[0].a1 = 0; out[0].b1 = e;
        return 1;
    }
    const int64_t ph0 = ((64 - off) & 63) >> 3;
    const int64_t ph1 = (ph0 - (e & 7)) & 7;
    const int64_t qs0 = m * bid / bn;
    const int64_t qs1 = m * (bid + 1) / bn;
    int64_t lo0, hi0, lo1, hi1;
    if (bid == 0) { lo0 = 0; } else {
        lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7);
        if (lo0 > e) { lo0 = e; }
    }
    hi0 = qs1 * kk + ((ph0 - qs1 * kk) & 7);
    if (hi0 > e) { hi0 = e; }
    if (bid == bn - 1) { hi0 = e; }
    if (bid == 0) { lo1 = (ph1 < e) ? ph1 : e; } else {
        lo1 = qs0 * kk + ((ph1 - qs0 * kk) & 7);
        if (lo1 > e) { lo1 = e; }
    }
    hi1 = qs1 * kk + ((ph1 - qs1 * kk) & 7);
    if (hi1 > e) { hi1 = e; }
    if (bid == bn - 1) { hi1 = e; }
    if (lo0 > hi0) { lo0 = hi0; }
    if (lo1 > hi1) { lo1 = hi1; }
    int64_t qa0 = 0x7FFFFFFFFFFFFFFFLL;
    int64_t qa1 = 0;
    if (lo0 < hi0) { qa0 = lo0 / kk; qa1 = (hi0 + kk - 1) / kk; }
    if (lo1 < hi1) {
        const int64_t t0 = lo1 / kk;
        const int64_t t1 = (hi1 + kk - 1) / kk;
        if (t0 < qa0) { qa0 = t0; }
        if (t1 > qa1) { qa1 = t1; }
    }
    if (qa0 < 0) { qa0 = 0; }
    if (qa1 > m) { qa1 = m; }
    if (qa0 < qa1) {
        out[0].q0 = qa0; out[0].q1 = qa1;
        out[0].a0 = lo0; out[0].b0 = hi0;
        out[0].a1 = lo1; out[0].b1 = hi1;
    }
    if (ph1 > 0 && hi0 == e && lo0 < hi0) {
        out[1].a0 = 0; out[1].b0 = 0;
        out[1].a1 = 0; out[1].b1 = (ph1 < e) ? ph1 : e;
        out[1].q0 = 0;
        out[1].q1 = (out[1].b1 + kk - 1) / kk;
        if (out[1].q1 > m) { out[1].q1 = m; }
    }
    if (out[0].q0 >= out[0].q1 && out[1].q0 >= out[1].q1) { return 0; }
    return 2;
}
'''

# 每个变体 = 一段 CORE 文本 + 一个 traits 结构
DRIVER = r'''
// ---------------- 变体分派 ----------------
struct VOld {
    typedef v_old::RadiusCoreArgs Args;
    template <int DD, bool FP16>
    static void Run(const Args &a, int64_t q0, int64_t q1, int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
        v_old::RadiusRunRange<DD, FP16>(a, q0, q1, a0, b0, a1, b1);
    }
};
struct VNew {
    typedef v_new::RadiusCoreArgs Args;
    template <int DD, bool FP16>
    static void Run(const Args &a, int64_t q0, int64_t q1, int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
        v_new::RadiusRunRange<DD, FP16>(a, q0, q1, a0, b0, a1, b1);
    }
};

template <class VP>
static void fill_args(typename VP::Args &a, const CaseIn &c, const Gate &g,
                      int64_t q0, int64_t q1, __gm__ uint8_t *xp, __gm__ uint8_t *yp,
                      __gm__ int64_t *px, __gm__ int64_t *py, __gm__ int64_t *o0) {
    a.m = c.M; a.k = c.K;
    a.bx = (int64_t)c.px.size() - 1;
    a.by = (int64_t)c.py.size() - 1;
    a.n = c.N;
    a.q0 = q0; a.q1 = q1;
    a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    a.r = c.r;
    a.ignSame = c.ign;
    a.seg = g.seg; a.probe = g.probe; a.bhead = g.bhead; a.qblk = g.qblk;
    a.x = xp; a.y = yp; a.px = px; a.py = py;
    a.o0 = o0; a.o1 = o0 + c.M * c.K;
}

template <class VP, int DD, bool FP16>
static void run_core(const CaseIn &c, int64_t bn, int64_t offbytes, std::vector<int64_t> &buf,
                     int64_t &writes) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    const size_t units = (size_t)(2 * E + 2 * PAD + 8);
    uint8_t *raw = (uint8_t *)AB_ALIGNED_MALLOC(units * sizeof(int64_t) + 64);
    int64_t *base = (int64_t *)raw;
    for (size_t t = 0; t < units; ++t) { base[t] = 424242; }
    __gm__ int64_t *o0 = base + PAD + offbytes / 8;
    const int64_t off = (int64_t)((uintptr_t)o0 & 63u);
    const Gate g = gate_of(c);
    __gm__ uint8_t *xp = (__gm__ uint8_t *)c.xbuf.data();
    __gm__ uint8_t *yp = (__gm__ uint8_t *)c.ybuf.data();
    __gm__ int64_t *px = (__gm__ int64_t *)c.px.data();
    __gm__ int64_t *py = (__gm__ int64_t *)c.py.data();
    for (int64_t bid = 0; bid < bn; ++bid) {
        Seg sg[2];
        const int ns = plan_segs(c.M, c.K, bn, bid, off, sg);
        for (int s = 0; s < ns; ++s) {
            if (sg[s].q0 >= sg[s].q1) { continue; }
            typename VP::Args a;
            fill_args<VP>(a, c, g, sg[s].q0, sg[s].q1, xp, yp, px, py, o0);
            VP::template Run<DD, FP16>(a, sg[s].q0, sg[s].q1, sg[s].a0, sg[s].b0, sg[s].a1, sg[s].b1);
        }
    }
    buf.assign(base, base + units);
    writes = 0;
    AB_ALIGNED_FREE(raw);
}

template <class VP>
static void run_any(const CaseIn &c, int64_t bn, int64_t offbytes, std::vector<int64_t> &buf,
                    int64_t &writes) {
    if (c.D == 3) {
        if (c.fp16) { run_core<VP, 3, true>(c, bn, offbytes, buf, writes); }
        else        { run_core<VP, 3, false>(c, bn, offbytes, buf, writes); }
    } else {
        if (c.fp16) { run_core<VP, 2, true>(c, bn, offbytes, buf, writes); }
        else        { run_core<VP, 2, false>(c, bn, offbytes, buf, writes); }
    }
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s <cases.txt>\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { fprintf(stderr, "打不开 %s\n", argv[1]); return 2; }
    const int64_t ncase = atoll(tok(f).c_str());
    const bool verbose = (argc > 2) && strcmp(argv[2], "v") == 0;
    const bool time_mode = (argc > 2) && strcmp(argv[2], "time") == 0;
    int64_t nrun = 0, nfail = 0, nskip = 0;
    int64_t c_seg = 0, c_noseg = 0, c_probe = 0, c_bhead = 0, c_qblk = 0;
    static const int64_t BNS[3] = {1, 3, 40};
    static const int64_t OFFS[2] = {0, 8};
    for (int64_t ci = 0; ci < ncase; ++ci) {
        CaseIn c;
        c.N = atoll(tok(f).c_str());
        c.M = atoll(tok(f).c_str());
        c.D = atoll(tok(f).c_str());
        c.K = atoll(tok(f).c_str());
        c.ign = (atoll(tok(f).c_str()) != 0);
        c.fp16 = (tok(f) == "f16");
        c.r = (float)strtod(tok(f).c_str(), nullptr);
        const int64_t bx = atoll(tok(f).c_str());
        const int64_t by = atoll(tok(f).c_str());
        c.px.resize((size_t)bx + 1);
        for (int64_t i = 0; i <= bx; ++i) { c.px[(size_t)i] = atoll(tok(f).c_str()); }
        c.py.resize((size_t)by + 1);
        for (int64_t i = 0; i <= by; ++i) { c.py[(size_t)i] = atoll(tok(f).c_str()); }
        c.xbuf = unhex(tok(f));
        c.ybuf = unhex(tok(f));
        if (verbose) {
            fprintf(stderr, "[case %lld] N=%lld M=%lld D=%lld K=%lld fp16=%d bx=%lld by=%lld\n",
                    (long long)ci, (long long)c.N, (long long)c.M, (long long)c.D, (long long)c.K,
                    (int)c.fp16, (long long)bx, (long long)by);
            fflush(stderr);
        }
        if (c.K <= 0) { ++nskip; continue; }          // K==0：kernel 侧 Process 直接早退，CORE 不跑
        {
            const Gate g0 = gate_of(c);
            if (g0.seg) { ++c_seg; } else { ++c_noseg; }
            if (g0.probe) { ++c_probe; }
            if (g0.bhead) { ++c_bhead; }
            if (g0.qblk > 0) { ++c_qblk; }
        }
        for (int bi = 0; bi < 3; ++bi) {
            int64_t bn = BNS[bi];
            if (bn > c.M) { bn = (c.M > 0) ? c.M : 1; }
            for (int oi = 0; oi < 2; ++oi) {
                if (time_mode) {
                    // 计时模式：只跑新变体，min-of-5（含 40 核串行 + 缓冲分配）
                    double best = 1e30;
                    std::vector<int64_t> bt;
                    int64_t wt = 0;
                    for (int rep = 0; rep < 5; ++rep) {
                        const auto t0 = std::chrono::steady_clock::now();
                        run_any<VNew>(c, bn, OFFS[oi], bt, wt);
                        const auto t1 = std::chrono::steady_clock::now();
                        const double us = std::chrono::duration<double, std::micro>(t1 - t0).count();
                        if (us < best) { best = us; }
                    }
                    ++nrun;
                    int64_t hh = 0;
                    {
                        const int64_t E0 = c.M * c.K;
                        for (int64_t t = 0; t < E0; ++t) {
                            if (bt[64 + t] != -1 && bt[64 + E0 + t] != -1) { ++hh; }
                        }
                    }
                    printf("TIME case=%lld bn=%lld off=%lld us=%.3f hits=%lld\n",
                           (long long)ci, (long long)bn, (long long)OFFS[oi], best, (long long)hh);
                    continue;
                }
                std::vector<int64_t> bo, bnw;
                int64_t wa = 0, wb = 0;
                run_any<VOld>(c, bn, OFFS[oi], bo, wa);
                run_any<VNew>(c, bn, OFFS[oi], bnw, wb);
                ++nrun;
                if (bo.size() != bnw.size() || memcmp(bo.data(), bnw.data(), bo.size() * sizeof(int64_t)) != 0) {
                    ++nfail;
                    int64_t nd = 0;
                    for (size_t t = 0; t < bo.size() && t < bnw.size(); ++t) { if (bo[t] != bnw[t]) { ++nd; } }
                    printf("DIFF case=%lld N=%lld M=%lld D=%lld K=%lld ign=%d fp16=%d r=%g "
                           "bx=%lld by=%lld bn=%lld off=%lld 单元差=%lld\n",
                           (long long)ci, (long long)c.N, (long long)c.M, (long long)c.D,
                           (long long)c.K, (int)c.ign, (int)c.fp16, (double)c.r,
                           (long long)bx, (long long)by, (long long)bn, (long long)OFFS[oi],
                           (long long)nd);
                }
            }
        }
    }
    printf("用例 %lld（跳过 K=0 的 %lld 条），比对 %lld 组（组 = 用例 × bn{1,3,40} × 基址偏移{0,8}B），失败 %lld\n",
           (long long)ncase, (long long)nskip, (long long)nrun, (long long)nfail);
    printf("门控覆盖（按用例计）: seg=%lld noseg=%lld probe=%lld bhead=%lld qblk>0=%lld\n",
           (long long)c_seg, (long long)c_noseg, (long long)c_probe, (long long)c_bhead, (long long)c_qblk);
#ifdef AB_HAS_INSTR
    printf("入口计数 v_new: plain=%lld fill=%lld oldq=%lld blk=%lld\n",
           v_new::g_n_plain, v_new::g_n_fill, v_new::g_n_oldq, v_new::g_n_blk);
#endif
    fclose(f);
    return nfail == 0 ? 0 : 1;
}
'''


def load_sim():
    spec = importlib.util.spec_from_file_location('radius_hostsim', HOSTSIM)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def read_text(path):
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def core_of(path):
    src = read_text(path)
    beg = '// ======== [CORE-BEGIN] ========'
    end = '// ======== [CORE-END] ========'
    return src.split(beg, 1)[1].split(end, 1)[0]


def variant_core(switches, instrument=False):
    """按 {name: 0/1} 覆写 v330 CORE 里的 `#define RADIUS_OPT_x 1`。

    instrument=True 时在每个"新分支入口"和 FillEmpty 入口挂计数器
    ⇒ 用来证明"输出相同"不是"新代码根本没跑"（AGENTS §8.5）。
    """
    core = core_of(NEW_KERNEL)
    for name, val in switches.items():
        old = '#define RADIUS_OPT_%s 1' % name
        new = '#define RADIUS_OPT_%s %d' % (name, val)
        if old not in core:
            raise SystemExit('v330 CORE 里找不到 `%s`' % old)
        core = core.replace(old, new)
    if instrument:
        anchor = '#ifndef RADIUS_OPT_FILLTAIL'
        if anchor not in core:
            raise SystemExit('v330 CORE 里找不到插桩锚点')
        core = core.replace(anchor,
                            'long long g_n_fill = 0, g_n_plain = 0, g_n_oldq = 0, g_n_blk = 0;\n' + anchor, 1)
        # 全是"表达式语句前缀"式插桩（不改括号结构），每条断言命中次数
        subs = [
            ('RadiusFillEmpty(o0, o1,',
             '(++g_n_fill, RadiusFillEmpty)(o0, o1,', 2),   # ScanQuery + ScanQueryPlain 各一处
            ('RadiusFillEmpty(a.o0, a.o1,',
             '(++g_n_fill, RadiusFillEmpty)(a.o0, a.o1,', 1),
            ('if (!a.seg) {\n        RadiusRunPlain<DD, FP16>',
             'if (!a.seg) {\n        ++g_n_plain;\n        RadiusRunPlain<DD, FP16>', 1),
            ('        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);',
             '        (void)(++g_n_blk), RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);', 1),
            ('        RadiusScanQuery<DD, FP16>(i, xb, xe,',
             '        (void)(++g_n_oldq), RadiusScanQuery<DD, FP16>(i, xb, xe,', 1),
        ]
        for a, b, want in subs:
            cnt = core.count(a)
            if cnt != want:
                raise SystemExit('插桩锚点 `%s` 命中 %d 次（应为 %d）'
                                 % (a.replace('\n', '\\n'), cnt, want))
            core = core.replace(a, b)
    return core


def build(name, switches, instrument=False):
    core_old = core_of(OLD_KERNEL)
    core_new = variant_core(switches, instrument)
    src = (PRELUDE + HELPERS
           + 'namespace v_old {\n' + core_old + '\n}  // namespace v_old\n'
           + 'namespace v_new {\n' + core_new + '\n}  // namespace v_new\n'
           + ('#define AB_HAS_INSTR 1\n' if instrument else '')
           + DRIVER)
    os.makedirs(OUTD, exist_ok=True)
    sp = os.path.join(OUTD, 'ab_%s.cpp' % name)
    exe = os.path.join(OUTD, 'ab_%s.exe' % name)
    with open(sp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    p = subprocess.run(['g++', '-O2', '-std=c++17', '-w', '-o', exe, sp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败 [%s]:\n%s' % (name, (p.stderr or '')[:4000]))
        return None
    return exe


# ---------------- 用例生成 ----------------
def pack_pts(pts, fp16):
    fmt = '<e' if fp16 else '<f'
    out = bytearray()
    for p in pts:
        for c in p:
            out += struct.pack(fmt, float(c))
    return bytes(out)


def mk(rng, n, m, d, k, ign, fp16, r, batch, cuts=None):
    lo, hi = -2.0, 2.0
    x = [[rng.uniform(lo, hi) for _ in range(d)] for _ in range(n)]
    y = [[rng.uniform(lo, hi) for _ in range(d)] for _ in range(m)]
    if batch == 'single':
        px, py = [0, n], [0, m]
    elif batch == 'multi':
        nb = min(4, max(2, max(1, m) // 3))
        px = sorted(set([0] + [rng.randint(0, n) for _ in range(nb - 1)] + [n]))
        by = len(px) - 1
        py = sorted(set([0] + [rng.randint(0, m) for _ in range(by - 1)] + [m]))
        while len(py) < by + 1:
            py.append(m)
    elif batch == 'xmulti':   # x 多批、y 单批（bx>1, by==1）
        px = sorted(set([0] + [rng.randint(0, n) for _ in range(2)] + [n]))
        py = [0, m]
    elif batch == 'ymulti':   # bx==1, by>1
        by = 3
        py = sorted(set([0] + [rng.randint(0, m) for _ in range(by - 1)] + [m]))
        while len(py) < by + 1:
            py.append(m)
        px = [0, n]
    elif batch == 'emptyx':   # 中间批为空（px 有相等相邻项）
        px = [0, n // 2, n // 2, n] if n >= 2 else [0, 0, n]
        py = [0, m // 2, m] if m >= 2 else [0, m]
    else:
        raise SystemExit('bad batch ' + batch)
    if cuts is not None:
        px, py = cuts
    return {'n': n, 'm': m, 'd': d, 'k': k, 'ign': ign, 'fp16': fp16, 'r': r,
            'px': [int(v) for v in px], 'py': [int(v) for v in py], 'x': x, 'y': y}


def case_tokens(c):
    t = [str(c['n']), str(c['m']), str(c['d']), str(c['k']), str(c['ign']),
         'f16' if c['fp16'] else 'f32', repr(c['r']),
         str(len(c['px']) - 1), str(len(c['py']) - 1)]
    t += [str(v) for v in c['px']]
    t += [str(v) for v in c['py']]
    t.append(pack_pts(c['x'], c['fp16']).hex() or '-')
    t.append(pack_pts(c['y'], c['fp16']).hex() or '-')
    return t


def make_specs():
    """确定性用例清单（与随机填充完全分开，任何一条都可复算）。"""
    spec = []   # (n, m, d, k, ign, fp16, r, batch)
    BATCH = ('single', 'multi', 'xmulti', 'ymulti')
    # A. 主网格：d × dtype × batch × k × 两档 (n,m,r,ign)
    for fp16 in (False, True):
        for d in (2, 3):
            for b in BATCH:
                for k in (1, 2, 4, 8, 32, 64, 128):
                    spec.append((64, 37, d, k, 0, fp16, 1.0, b))
                    spec.append((200, 13, d, k, 1, fp16, 0.5, b))
    # B. r 的两个极端（r=0 整段空 / r=1e30 全命中）+ k 全档
    for fp16 in (False, True):
        for d in (2, 3):
            for k in (1, 2, 4, 8, 32, 64, 128):
                for r in (0.0, 1e30):
                    spec.append((50, 20, d, k, 0, fp16, r, 'single'))
                    spec.append((50, 20, d, k, 1, fp16, r, 'multi'))
    # C. n 边界（0/1/7/64/200）× batch
    for fp16 in (False, True):
        for d in (2, 3):
            for n in (0, 1, 7, 64, 200):
                for b in ('single', 'multi', 'ymulti'):
                    spec.append((n, 9, d, 32, 1 if n % 2 else 0, fp16, 1.0, b))
    # D. m 边界（0/1/2/75/200）
    for fp16 in (False, True):
        for d in (2, 3):
            for m in (0, 1, 2, 200):
                for b in ('single', 'multi', 'ymulti'):
                    spec.append((97, m, d, 32, 0, fp16, 1.0, b))
    # E. 退化：单点 / 单查询 / 空 x 批 / k=1
    for fp16 in (False, True):
        for d in (2, 3):
            spec.append((1, 1, d, 4, 0, fp16, 1.0, 'single'))
            spec.append((1, 1, d, 4, 1, fp16, 1.0, 'single'))
            spec.append((1, 12, d, 16, 1, fp16, 1.0, 'single'))
            spec.append((120, 1, d, 32, 0, fp16, 1.0, 'multi'))
            spec.append((8, 8, d, 1, 0, fp16, 1.0, 'emptyx'))
            spec.append((8, 8, d, 7, 1, fp16, 0.7, 'emptyx'))
    # F. 随机填充（宽域），固定种子 ⇒ 可复算
    rng = random.Random(330019)
    for _ in range(200):
        n = rng.choice([0, 1, 2, 3, 7, 16, 33, 64, 129, 200])
        m = rng.choice([0, 1, 2, 3, 5, 17, 64])
        d = rng.choice([2, 3])
        k = rng.choice([1, 2, 3, 4, 5, 8, 12, 16, 32, 33, 64, 100, 128])
        ign = rng.randint(0, 1)
        fp16 = bool(rng.randint(0, 1))
        r = rng.choice([0.0, 0.25, 0.5, 1.0, 1.5, 1e30])
        b = rng.choice(BATCH + ('emptyx',))
        spec.append((n, m, d, k, ign, fp16, r, b))
    return spec


def write_cases(path):
    rng = random.Random(20261120)
    spec = make_specs()
    cases = []
    for (n, m, d, k, ign, fp16, r, b) in spec:
        cases.append(mk(rng, n, m, d, k, ign, fp16, r, b))
    # G. 真实 c1/c7 形状（第 136 炮的读数据反推：m·k=2400、单批、bn=40）
    for fp16 in (False, True):
        cases.append(mk(rng, 4474, 75, 3, 32, 0, fp16, 1.0, 'single'))
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(str(len(cases)) + '\n')
        for c in cases:
            f.write(' '.join(case_tokens(c)) + '\n')
    return len(cases)


VARIANTS = {
    'new':      ({}, False),                         # 全开（= 发货形态）
    'fill0':    ({'FILLTAIL': 0}, False),            # 单独回退 FillTail
    'plain0':   ({'PLAIN': 0}, False),               # 单独回退 Plain
    'both0':    ({'FILLTAIL': 0, 'PLAIN': 0}, False),# 全回退（应 = v325 逐字节）
    'instr':    ({}, True),                          # 同 new + 入口计数（证明新分支真跑）
    'instr0':   ({'FILLTAIL': 0, 'PLAIN': 0}, True), # 全回退 + 计数（应 plain=0）
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default=None, choices=sorted(VARIANTS))
    args = ap.parse_args()
    os.makedirs(OUTD, exist_ok=True)
    cp = os.path.join(OUTD, 'cases.txt')
    ncase = write_cases(cp)
    print('用例 %d 条 -> %s' % (ncase, cp))
    names = [args.only] if args.only else list(VARIANTS)
    rc = 0
    for nm in names:
        sw, ins = VARIANTS[nm]
        exe = build(nm, sw, ins)
        if exe is None:
            rc = 1
            continue
        p = subprocess.run([exe, cp], capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        with open(os.path.join(OUTD, 'ab_%s.log' % nm), 'w', encoding='utf-8', newline='\n') as f:
            f.write('$ %s %s\n' % (exe, cp))
            f.write(out)
        print('[%s] %s' % (nm, ' | '.join(out.strip().splitlines()[-2:]) if out.strip() else '(无输出)'))
        if p.returncode != 0:
            rc = 1
            for ln in out.splitlines():
                if ln.startswith('DIFF'):
                    print('   ' + ln)
    return rc


if __name__ == '__main__':
    sys.exit(main())
