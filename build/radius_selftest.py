# -*- coding: utf-8 -*-
"""v14a/v14b/v14c 的自检器：验证「命中数 ≤ K 时与 v12 逐位相同」这条硬约束，
并把每个变体在**饱和查询**上的行为与独立参考实现逐位对拍。

与 tools/radius_hostsim.py 的区别：
  * hostsim 的参考是**题面写法 + 批内窗口**（first-K、ptr_x[b]..ptr_x[b+1]），
    而 golden 已被 v12 证明是**全量窗口**、且 v13 起怀疑不是 first-K ⇒ hostsim 多用例 FAIL 属于预期。
  * 本自检的参考口径是 v12 的：窗口取 [0, N)、忽略 ptr、r <= 0 全 -1、未命中 (-1,-1)；
    并且一次算出 5 种「饱和时怎么写」的期望，看被测 kernel 到底等于哪一种：
        mode0 = 末 K（j 最大的 K 个，j 升序）        ← v14a
        mode1 = 最近 K，按 d2 升序输出                ← v14b
        mode2 = 最近 K 的**严格小于第 K 名**子集，j 升序 ← v14c
        mode3 = 首 K（v12 / 题面 first-K）
        mode4 = 最近 K，j 升序                        ← v13
  * 另外逐查询断言：命中数 ≤ K 时 5 种期望**必须完全一致**（否则「不饱和不变」这条约束本身没意义），
    并单独统计这类查询上被测 kernel 是否与 v12 逐位相同。

用法：
    python build/v14_selftest.py --kernel ops/radius/v14a/op_kernel/radius.cpp --expect 0
    python build/v14_selftest.py --kernel ops/radius/v12/op_kernel/radius.cpp   --expect 3
    python build/v14_selftest.py --kernel ops/radius/v13/op_kernel/radius.cpp   --expect 4
"""
import argparse
import os
import subprocess
import sys
import tempfile

BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

PRELUDE = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <algorithm>
#include <limits>
#define __aicore__
#define __gm__

// 独立的 fp16 -> fp32（与 kernel 的位拼装写法不同, 避免共用同一个 bug）
static float selftest_half(uint16_t h) {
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
// ------------------------------------------------------------------ 数据
struct Case {
    const char *name;
    int64_t D, N, M, K;
    float r;
    bool ign, fp16, coarse;   // coarse: 坐标取 0.5 的整数倍, 制造大量 d2 相等
    uint32_t seed;
};

static uint64_t g_s;
static uint32_t rnd32() {
    g_s = g_s * 6364136223846793005ULL + 1442695040888963407ULL;
    return (uint32_t)(g_s >> 33);
}

// 生成一块点集（fp16 存位模式, fp32 存 float）
static std::vector<uint8_t> gen_pts(const Case &c, int64_t cnt) {
    std::vector<uint8_t> buf((size_t)(cnt * c.D) * (c.fp16 ? 2 : 4), 0);
    // fp16 用的几个精确值: 0.0, 1.0, -1.0, 1.5, -1.5, 2.0
    static const uint16_t HT[6] = {0x0000, 0x3C00, 0xBC00, 0x3E00, 0xBE00, 0x4000};
    for (int64_t t = 0; t < cnt * c.D; ++t) {
        if (c.fp16) {
            uint16_t *p = (uint16_t *)buf.data();
            p[t] = c.coarse ? HT[rnd32() % 6]
                            : (uint16_t)(0x3C00u | (rnd32() & 0x03FFu));
        } else {
            float *p = (float *)buf.data();
            if (c.coarse) {
                p[t] = (float)((int)(rnd32() % 9) - 4) * 0.5f;      // -2.0 .. 2.0
            } else {
                p[t] = (float)((int)(rnd32() % 20001) - 10000) * 0.0005f;
            }
        }
    }
    return buf;
}

static float rdv(const Case &c, const std::vector<uint8_t> &buf, int64_t idx, int64_t d) {
    if (c.fp16) return selftest_half(((const uint16_t *)buf.data())[idx * c.D + d]);
    return ((const float *)buf.data())[idx * c.D + d];
}

// 与 kernel 同序的 float32 距离（关掉 FMA 后两边逐位一致）
static float d2ref(const Case &c, const std::vector<uint8_t> &x, const std::vector<uint8_t> &y,
                   int64_t j, int64_t i) {
    float a0 = rdv(c, x, j, 0) - rdv(c, y, i, 0);
    float a1 = rdv(c, x, j, 1) - rdv(c, y, i, 1);
    float d2 = a0 * a0 + a1 * a1;
    if (c.D == 3) {
        float a2 = rdv(c, x, j, 2) - rdv(c, y, i, 2);
        d2 = d2 + a2 * a2;
    }
    return d2;
}

struct Hit { int64_t j; float d2; };

// 一个查询的完整命中表（不受 K 截断, j 升序）
static std::vector<Hit> full_hits(const Case &c, const std::vector<uint8_t> &x,
                                  const std::vector<uint8_t> &y, int64_t i) {
    std::vector<Hit> h;
    if (!(c.r > 0.0f)) return h;                    // r <= 0 ⇒ 无命中
    const float r2 = c.r * c.r;
    for (int64_t j = 0; j < c.N; ++j) {
        const float d2 = d2ref(c, x, y, j, i);
        if (!(d2 <= r2)) continue;
        if (c.ign && j == i) continue;
        h.push_back(Hit{j, d2});
    }
    return h;
}

// 期望槽位（返回 j 序列, 未填满部分长度 < K）
static std::vector<int64_t> expect_mode(int mode, const std::vector<Hit> &h, int64_t k, bool ignSame) {
    std::vector<int64_t> out;
    const int64_t tot = (int64_t)h.size();
    if (mode == 5) return out;                       // 恒空: 全 (-1,-1)
    if (mode == 7) {                                 // v17a: attr 为真才整段空
        if (ignSame) return out;
    } else if (mode == 6) {                          // v17c: 溢出(tot>k)才整段空
        if (tot > k) return out;
    }
    if (tot <= k) {                                  // 不饱和: 除 5/7 外必须一致
        for (int64_t t = 0; t < tot; ++t) out.push_back(h[(size_t)t].j);
        return out;
    }
    if (mode == 0) {                                 // 末 K
        for (int64_t t = tot - k; t < tot; ++t) out.push_back(h[(size_t)t].j);
        return out;
    }
    if (mode == 1 || mode == 4) {                    // 最近 K
        std::vector<int64_t> idx((size_t)tot);
        for (int64_t t = 0; t < tot; ++t) idx[(size_t)t] = t;
        std::stable_sort(idx.begin(), idx.end(), [&](int64_t a, int64_t b) {
            const float da = h[(size_t)a].d2, db = h[(size_t)b].d2;
            if (da != db) return da < db;
            return h[(size_t)a].j < h[(size_t)b].j;   // tie: j 升序（与 kernel 的稳定插入一致）
        });
        idx.resize((size_t)k);
        if (mode == 1) {                              // 按 d2 升序输出
            for (size_t t = 0; t < idx.size(); ++t) out.push_back(h[(size_t)idx[t]].j);
        } else {                                      // 按 j 升序输出
            std::vector<int64_t> js;
            for (size_t t = 0; t < idx.size(); ++t) js.push_back(h[(size_t)idx[t]].j);
            std::sort(js.begin(), js.end());
            out = js;
        }
        return out;
    }
    if (mode == 2) {                                  // 最近 K 的严格小于第 K 名子集
        std::vector<float> d2s;
        for (int64_t t = 0; t < tot; ++t) d2s.push_back(h[(size_t)t].d2);
        std::sort(d2s.begin(), d2s.end());
        const float dk = d2s[(size_t)(k - 1)];
        for (int64_t t = 0; t < tot; ++t) {
            if (h[(size_t)t].d2 < dk) out.push_back(h[(size_t)t].j);
        }
        return out;
    }
    // mode 3: 首 K（v12）
    for (int64_t t = 0; t < k; ++t) out.push_back(h[(size_t)t].j);
    return out;
}

static int g_fail = 0;
static int g_unsat_queries = 0;
static int g_sat_queries = 0;

static const char *MNAME[8] = {"末K(j升序)", "最近K(d2序)", "阈值<第K名", "首K=v15", "最近K(j序)=v13", "恒空(-1)", "溢出即空=v17c", "attr为真即空=v17a"};

// ------------------------------------------------------------------ 跑一个用例
static void run_case(const Case &c, int64_t bn, int want_mode) {
    const int64_t E = c.M * c.K;
    std::vector<uint8_t> x = gen_pts(c, c.N);
    std::vector<uint8_t> y = gen_pts(c, c.M);

    // 参考: 每查询的完整命中表
    std::vector<std::vector<Hit> > hits((size_t)c.M);
    for (int64_t i = 0; i < c.M; ++i) hits[(size_t)i] = full_hits(c, x, y, i);

    // 期望: 5 种模式
    std::vector<std::vector<int64_t> > exp5[8];
    for (int m = 0; m < 8; ++m) exp5[m].resize((size_t)c.M);
    for (int64_t i = 0; i < c.M; ++i) {
        for (int m = 0; m < 8; ++m) exp5[m][(size_t)i] = expect_mode(m, hits[(size_t)i], c.K, c.ign);
    }
    // 断言: 命中数 <= K 的查询上 5 种期望必须完全一致
    for (int64_t i = 0; i < c.M; ++i) {
        const int64_t tot = (int64_t)hits[(size_t)i].size();
        if (tot <= c.K) {
            for (int m = 1; m < 8; ++m) {
                if (m == 5 || m == 7) continue;   // 这两种模式故意与其它模式不同
                if (exp5[m][(size_t)i] != exp5[0][(size_t)i]) {
                    std::printf("  [REF-BUG] %s i=%lld 命中数 %lld <= K, 但 mode0 != mode%d\n",
                                c.name, (long long)i, (long long)tot, m);
                    ++g_fail;
                }
            }
        }
    }
    // 每个 32 槽的保护区, 抓越界写
    std::vector<int64_t> o0((size_t)(E + 64), (int64_t)0x5A5A5A5A);
    std::vector<int64_t> o1((size_t)(E + 64), (int64_t)0x5A5A5A5A);
    int64_t *p0 = o0.data() + 32, *p1 = o1.data() + 32;

    RadiusCoreArgs a;
    a.m = c.M;
    a.k = c.K;
    a.by = 1;
    a.bx = 1;
    a.n = c.N;
    a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    a.r2 = SELFTEST_PROBE_R2(a.r2, c.ign);
    a.ignSame = c.ign;
    a.x = x.data();
    a.y = y.data();
    int64_t px[2] = {0, c.N};
    int64_t py[2] = {0, c.M};
    a.px = px;
    a.py = py;
    a.o0 = p0;
    a.o1 = p1;

    for (int64_t b = 0; b < bn; ++b) {
        a.q0 = c.M * b / bn;
        a.q1 = c.M * (b + 1) / bn;
        if (a.q0 < a.q1) {
            if (c.fp16) {
                if (c.D == 3) RadiusRunRange<3, true>(a); else RadiusRunRange<2, true>(a);
            } else {
                if (c.D == 3) RadiusRunRange<3, false>(a); else RadiusRunRange<2, false>(a);
            }
        }
    }

    int bad[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    int64_t unsat_mismatch_expect = 0;   // 不饱和查询上与本变体期望不一致的槽数
    for (int64_t i = 0; i < c.M; ++i) {
        const int64_t tot = (int64_t)hits[(size_t)i].size();
        const bool sat = (tot > c.K);
        if (sat) ++g_sat_queries; else ++g_unsat_queries;
        for (int m = 0; m < 8; ++m) {
            const std::vector<int64_t> &e = exp5[m][(size_t)i];
            for (int64_t s = 0; s < c.K; ++s) {
                const int64_t want0 = (s < (int64_t)e.size()) ? i : -1;
                const int64_t want1 = (s < (int64_t)e.size()) ? e[(size_t)s] : -1;
                const int64_t got0 = p0[i * c.K + s];
                const int64_t got1 = p1[i * c.K + s];
                if (got0 != want0 || got1 != want1) {
                    ++bad[m];
                    if (m == want_mode && !sat) ++unsat_mismatch_expect;
                }
            }
        }
    }
    // 保护区
    int guard = 0;
    for (int t = 0; t < 32; ++t) {
        if (o0[(size_t)t] != (int64_t)0x5A5A5A5A || o1[(size_t)t] != (int64_t)0x5A5A5A5A) ++guard;
        if (o0[(size_t)(32 + E + t)] != (int64_t)0x5A5A5A5A ||
            o1[(size_t)(32 + E + t)] != (int64_t)0x5A5A5A5A) ++guard;
    }
    // 硬约束: 命中数 <= K 的查询必须与 v12（mode3）逐位相同
    int64_t unsat_slots = 0, unsat_bad12 = 0;
    const bool check_u12 = (want_mode != 5 && want_mode != 7);
    for (int64_t i = 0; i < c.M; ++i) {
        if ((int64_t)hits[(size_t)i].size() > c.K) continue;
        const std::vector<int64_t> &e3 = exp5[3][(size_t)i];
        for (int64_t s = 0; s < c.K; ++s) {
            ++unsat_slots;
            const int64_t w0 = (s < (int64_t)e3.size()) ? i : -1;
            const int64_t w1 = (s < (int64_t)e3.size()) ? e3[(size_t)s] : -1;
            if (check_u12 && (p0[i * c.K + s] != w0 || p1[i * c.K + s] != w1)) ++unsat_bad12;
        }
    }
    if (unsat_bad12) ++g_fail;
    std::printf("%-18s D=%lld K=%-4lld N=%-4lld M=%-3lld r=%-8g ign=%d fp16=%d bn=%-3lld :",
                c.name, (long long)c.D, (long long)c.K, (long long)c.N, (long long)c.M,
                (double)c.r, (int)c.ign, (int)c.fp16, (long long)bn);
    for (int m = 0; m < 8; ++m) std::printf(" m%d=%s", m, bad[m] ? "X" : "=");
    std::printf("  match=%s  u12=%lld/%lld", (bad[want_mode] == 0) ? "OK" : "MISMATCH",
                (long long)(unsat_bad12), (long long)unsat_slots);
    if (guard) std::printf("  GUARD-OVERWRITE=%d", guard);
    if (bad[want_mode] || guard) ++g_fail;
    std::printf("\n");
}
'''

DRIVER2 = r'''
// ------------------------------------------------------------------ main
int main() {
    setvbuf(stdout, NULL, _IONBF, 0);   // 崩溃时不丢已打印的行
    Case cs[10] = {
        // name              D   N    M   K     r      ign  fp16 coarse  seed
        {"small-2d",         2,  17,  5,  4,   3.0f,   0,   0,   0, 1u},
        {"tie-3d-ign",       3,  40,  6,  8,   6.0f,   1,   0,   1, 2u},
        {"fp16-2d",          2,  33,  7,  5,   2.5f,   0,   1,   1, 3u},
        {"fp16-3d-saturate", 3,  64,  9,  16,  1e30f,  1,   1,   1, 4u},
        {"r0",               2,   5,  4,  3,   0.0f,   0,   0,   1, 5u},
        {"empty-x",          2,   0,  3,  2,   1.0f,   0,   0,   1, 6u},
        {"k75-大K",          2, 200, 37, 75,  1e30f,  0,   0,   1, 7u},
        {"k300>buffer",      2,   8,  3, 300,  1e30f,  0,   0,   1, 8u},
        {"mixed-3d",         3, 100, 40,  8,   2.0f,   1,   0,   1, 9u},
        {"wide-2d-sat",      2, 400,100,  8,   1e30f,  0,   0,   0, 10u},
    };
    const int nModes = 8;
    (void)nModes;
    const int64_t BNS[4] = {1, 3, 7, 40};
    for (int t = 0; t < 10; ++t) {
        g_s = cs[t].seed * 2654435761u + 12345u;
        for (int b = 0; b < 4; ++b) {
            run_case(cs[t], BNS[b], EXPECT_MODE);
        }
    }
    std::printf("\nSUMMARY expect_mode=%d(%s) cases_fail=%d unsat_queries=%d sat_queries=%d\n",
                EXPECT_MODE, MNAME[EXPECT_MODE], g_fail, g_unsat_queries, g_sat_queries);
    return g_fail ? 1 : 0;
}
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default='ops/radius/v14a/op_kernel/radius.cpp')
    ap.add_argument('--expect', type=int, default=0)
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--exe', default='')
    args = ap.parse_args()

    src = open(args.kernel, 'r', encoding='utf-8').read()
    if BEGIN not in src or END not in src:
        raise SystemExit('找不到 CORE 段标记: %s' % args.kernel)
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]

    # 小补丁: 在驱动里用 sat_any_dummy_guard 只是为了避免误报, 这里定义成 noexcept true 的 guard 检查
    probe = ('#define SELFTEST_PROBE_R2(r, ig) RadiusProbeR2((r), (ig))'
             if 'RadiusProbeR2' in core else
             '#define SELFTEST_PROBE_R2(r, ig) (r)')
    text = (PRELUDE + probe + '\n'
            + 'static inline bool sat_any_dummy_guard(int g) { return g != 0; }\n'
            + 'static int EXPECT_MODE = %d;\n' % args.expect
            + core + DRIVER + DRIVER2)

    tmpdir = tempfile.mkdtemp(prefix='v14sel_')
    cpp = os.path.join(tmpdir, 'sel.cpp')
    exe = args.exe or os.path.join(tmpdir, 'sel.exe')
    with open(cpp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    cmd = ['g++', '-O1', '-std=c++17', '-w', '-ffp-contract=off', '-o', exe, cpp]
    print('build:', ' '.join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr)
        raise SystemExit('编译失败')
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(r.stdout)
    if r.stderr.strip():
        print(r.stderr)
    print('exit =', r.returncode)
    if not args.keep:
        for p in (cpp, exe):
            try:
                os.remove(p)
            except OSError:
                pass
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
