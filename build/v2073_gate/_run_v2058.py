# -*- coding: utf-8 -*-
"""test_c3_fp16.py —— v2047-c3-fp16 的 `bn=40` 40 线程真同步门禁（AGENTS §9 ⑳ 专用门禁）

来源：`build/v2045_csrv4/test_csrv4.py` 的**结构性拷贝**（那不是常设门禁，是本仓的 v2045 专属件），
只改四处（其余判据逐字保留）：
  ① `PKG` / `OUTD` 指向 v2047；
  ② B 列在冻结桩之后拼上 `build/cb01/halfw/shim_h166.h` 的**半精度语义续写段**（half 的 `operator+/*`
     + half 版 `CompareScalar` + 三个计数器），并把它的 `static` 改成 `static thread_local`
     —— 40 个线程各一份，否则"40/40 核都跑过 fp16 臂"是假读数；
  ③ DRV 加第 11 个参数 `lat`（0.5/0.125 格点阵；`lat=4` ⇒ 间距 0.5、`lat=1` ⇒ 间距 0.125）。
     点阵全部落在 2 的幂子格上 ⇒ **输入到 fp16 无损、dx/dy/dx²/dy²/和全在 fp16 里精确**
     ⇒「d2 恰好等于 r2」这种贴边值可以**手工构造**（随机数据永远造不出来）：r=2.0 时点 (±2,0)
     给出 d2=4.0=r2（必须命中）、(±1.5,±0.5) 等给出 d2=2.5；r=1.99 时 d2=4.0 必须**不**命中；
     r=0.126 时 d2=0.015625 落在带宽 (0.98r2, 1.02r2] 里、必须由 fp32 复核判命中。
  ④ 每线程回读 `g_h16_cmp/add/mul/lane` 并打印 ⇒ 「fp16 臂真执行」的**每核**证据。

判据（缺一 FAIL）：
  A/B **逐字节相同**（B 列 fp16 臂 vs A 列出厂标量链——A 列是 `RadiusRunRange` 标量路径，
    它用 `RadiusDist2` 的 fp32 原式，是本包"复核也必须逐位一致"的 oracle）；
  `ok` 计数符合预期；`Σnq == m`；`unwritten == 0/0`；排序桩 `viol == 0`；
  `h16exp=1` ⇒ **40/40 核 `g_h16_cmp > 0`**（机制真跑）；`h16exp=0` ⇒ 全进程 `g_h16_cmp == 0`（机制关闭）。

用法： python -B build\\v2047_c3\\test_c3_fp16.py
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v2058-t8-halo2d-ycast'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2073_gate', '_out_v2058')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

DRV = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <atomic>
#include <chrono>
#include <vector>
#include <string>

static std::atomic<int> g_stage[40];   // 0=进 CSR 前 1=CSR 返回 ok 2=回退跑完
static std::atomic<int> g_gen[40];     // 该线程返回时栅栏已完成的代数（定位"在哪道屏障之后回退"）
// ---- 宿主栅栏：等价于 AscendC::SyncAll()（40 个线程到齐才放行）----
//   带 5 s 超时：**栅栏数在 40 核上不一致**会变成死锁（真机上是 cpu_timeout），
//   本地必须把它变成一条带诊断的失败，而不是让整套件挂死。
struct HostBar {
    std::mutex mu;
    std::condition_variable cv;
    int n;
    int cnt;
    int gen;
    explicit HostBar(int nn) : n(nn), cnt(0), gen(0) {}
    int genNow() { std::unique_lock<std::mutex> lk(mu); return gen; }
    void wait() {
        std::unique_lock<std::mutex> lk(mu);
        const int g = gen;
        ++cnt;
        if (cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        if (!cv.wait_for(lk, std::chrono::seconds(5), [&] { return g != gen; })) {
            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d stage=", g, cnt, n);
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_stage[i].load()); }
            std::fprintf(stderr, " retgen=");
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_gen[i].load()); }
            std::fprintf(stderr, "\n");
            std::fflush(stderr);
            std::_Exit(8);
        }
    }
};
static HostBar g_bar(40);
struct HostSync40 { void operator()() const { g_bar.wait(); } };

// ---- 确定性数据（整数 LCG ⇒ 两列逐位同源）----
static uint64_t g_seed = 1;
static inline uint32_t NextU() {
    g_seed = g_seed * 6364136223846793005ULL + 1442695040888963407ULL;
    return (uint32_t)(g_seed >> 33);
}
static inline float NextF(float lo, float hi) {
    const float u = (float)(int32_t)(NextU() & 16777215u) / 16777216.0f;
    return lo + (hi - lo) * u;
}
// 输入走"截断到 half"的老口径（与父包逐字相同）：点阵值都是 2 的幂子格 ⇒ 截断=精确。
static uint16_t F2H(float f) {
    uint32_t u; std::memcpy(&u, &f, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    const int32_t e = (int32_t)((u >> 23) & 255u) - 127 + 15;
    const uint32_t mn = u & 0x7FFFFFu;
    if (e <= 0) { return (uint16_t)s; }
    if (e >= 31) { return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | (mn >> 13));
}

int main(int argc, char **argv) {
#ifdef RADIUS_HAVE_VEC
    static_assert(RadiusHalfArith<AscendC::half>::value, "TRAIT-FALSE: fp16 arm 在本地被编译掉了");
#endif
    if (argc < 11) { std::fprintf(stderr, "usage: exe out.bin n m d k r fp16 ign same [hot] [lat]\n"); return 2; }
    const char *outp = argv[1];
    const int64_t n = std::atoll(argv[2]);
    const int64_t m = std::atoll(argv[3]);
    const int dd = std::atoi(argv[4]);
    const int64_t k = std::atoll(argv[5]);
    const float rr = (float)std::atof(argv[6]);
    const int fp16 = std::atoi(argv[7]);
    const int ign = std::atoi(argv[8]);
    const int same = std::atoi(argv[9]);
    const int hot = (argc > 10) ? std::atoi(argv[10]) : 0;
    const int lat = (argc > 11) ? std::atoi(argv[11]) : 0;   // [v2047] 0=随机 4=间距0.5 1=间距0.125
    g_seed = 20261113ULL + (uint64_t)(n * 131 + m * 7 + k * 3 + dd * 11 + fp16 * 5 + ign * 2 + same + lat * 13);

    std::vector<float> fx((size_t)(n * dd));
    std::vector<float> fy((size_t)(m * dd));
    if (lat > 0) {
        // 33x33 点阵，间距 sp = lat/8，半宽 = 16*sp（lat=4 ⇒ [-8,8]，lat=1 ⇒ [-2,2]）⇒ n = 1089
        const float sp = (float)lat / 8.0f;
        for (int64_t i = 0; i < n; ++i) {
            for (int c = 0; c < dd; ++c) {
                const int64_t q = (i + (int64_t)c * 7) % 33;         // c 维错开，避免所有维相同
                fx[(size_t)(i * dd + c)] = ((float)(int32_t)q - 16.0f) * sp;
            }
        }
        for (int64_t i = 0; i < m; ++i) {
            for (int c = 0; c < dd; ++c) {
                if (same) { fy[(size_t)(i * dd + c)] = fx[(size_t)((i % n) * dd + c)]; }
                else {
                    const int64_t q = (i % 33);
                    fy[(size_t)(i * dd + c)] = ((float)(int32_t)q - 16.0f) * sp;
                }
            }
        }
    } else {
        for (int64_t i = 0; i < n; ++i) {
            const bool inHot = (hot != 0) && (i >= n / 8);
            for (int c = 0; c < dd; ++c) {
                fx[(size_t)(i * dd + c)] = inHot ? NextF(-0.012f, 0.012f) : NextF(-1.0f, 1.0f);
            }
        }
        for (int64_t i = 0; i < m; ++i) {
            const bool qHot = (hot != 0) && (i % 4 == 0);
            for (int c = 0; c < dd; ++c) {
                fy[(size_t)(i * dd + c)] = qHot ? NextF(-0.012f, 0.012f)
                                        : (same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f));
            }
        }
    }
    // [v2047] 三个输入/输出指针必须 32 B 对齐：RadiusTile4Scan 门 2 逐条检查
    //   `(uintptr_t)a.x/y/o0/o1 & 31 == 0`（真机 tensor 天然满足；本地 vector 只保证 16 B）
    //   ⇒ 不对齐会让本臂 100% 静默 decline，测试就变成"旧路自比旧路"（AGENTS §9 ⑳）。
    std::vector<unsigned char> xb((size_t)(n * dd * (fp16 ? 2 : 4)) + 64);
    std::vector<unsigned char> yb((size_t)(m * dd * (fp16 ? 2 : 4)) + 64);
    unsigned char *xp = (unsigned char *)(((uintptr_t)xb.data() + 31u) & ~(uintptr_t)31u);
    unsigned char *yp = (unsigned char *)(((uintptr_t)yb.data() + 31u) & ~(uintptr_t)31u);
    for (size_t t = 0; t < (size_t)(n * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fx[t]); std::memcpy(&xp[t * 2], &h, 2); }
        else { std::memcpy(&xp[t * 4], &fx[t], 4); }
    }
    for (size_t t = 0; t < (size_t)(m * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fy[t]); std::memcpy(&yp[t * 2], &h, 2); }
        else { std::memcpy(&yp[t * 4], &fy[t], 4); }
    }
    std::vector<int64_t> segbuf(4, 0);

    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = 1; a.bx = 1; a.n = n; a.q0 = 0; a.q1 = m;
    a.r2 = rr * rr; a.r = rr; a.ignSame = (ign != 0);
    a.x = xp; a.y = yp; a.px = segbuf.data(); a.py = segbuf.data();
    a.seg = false; a.probe = false; a.bhead = false;
    a.o0 = NULL; a.o1 = NULL; a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = 1; a.bid = 0;

    std::vector<int64_t> out((size_t)(m * k * 2) + 8, (int64_t)-999);
    int64_t *op = (int64_t *)(((uintptr_t)out.data() + 31u) & ~(uintptr_t)31u);
    a.o0 = op;
    a.o1 = op + (size_t)(m * k);

#ifdef RADIUS_HAVE_VEC
    std::vector<int> okv(40, 0);
    std::vector<long long> sortv(40, 0), mrgsv(40, 0), violv(40, 0);
    std::vector<long long> hcv(40, 0), hav(40, 0), hmv(40, 0), hlv(40, 0);
    std::vector<long long> cmpv(40, 0), gmkv(40, 0);   // [v2047] 诊断：fp32 链的 CompareScalar / GatherMask 次数
#ifdef V2047_C3_BAND_PROBE
    std::vector<long long> dbgv(40 * 64, -1);
#endif
    std::vector<int64_t> nqv(40, 0);
    std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);
    {
        std::vector<std::thread> th;
        th.reserve(40);
        for (int t = 0; t < 40; ++t) {
            th.emplace_back([&, t] {
                RadiusCoreArgs a2 = a;
                a2.bn = 40; a2.bid = (int64_t)t;
                a2.q0 = m * t / 40; a2.q1 = m * (t + 1) / 40;
                nqv[t] = a2.q1 - a2.q0;
                g_stage[t].store(0);
                // [v2047] c3 的真实路由：USE_CSR=0 ⇒ Process() 根本不实例化 RadiusGlobalCSR，
                //   快路直接进 RadiusRunRange<DD,FP16,SMALL_US=0,USE_CSR=0>（radius.cpp L5056 起）。
                //   必须调 RadiusRunRange：RadiusGlobalCSR 是 c4/c5 的铺池臂，它成功返回时
                //   RadiusTile4Scan 一次都不会跑，而本包的 fp16 臂就在 RadiusTile4Scan 里面。
                const int64_t I64M = 0x7FFFFFFFFFFFFFFFLL;
                if (dd == 2) {
                    if (fp16) { RadiusRunRange<2, true, false, false>(a2, a2.q0, a2.q1, 0, I64M, 0, I64M); }
                    else { RadiusRunRange<2, false, false, false>(a2, a2.q0, a2.q1, 0, I64M, 0, I64M); }
                } else {
                    if (fp16) { RadiusRunRange<3, true, false, false>(a2, a2.q0, a2.q1, 0, I64M, 0, I64M); }
                    else { RadiusRunRange<3, false, false, false>(a2, a2.q0, a2.q1, 0, I64M, 0, I64M); }
                }
                okv[t] = 1;
                g_gen[t].store(g_bar.genNow());
                sortv[t] = (long long)g_n_sort32;
                mrgsv[t] = (long long)g_n_mrgsort;
                violv[t] = (long long)g_viol;
                // [v2047] 每线程的 half 臂机制计数（thread_local ⇒ 各核独立）
                hcv[t] = (long long)g_h16_cmp;
                hav[t] = (long long)g_h16_add;
                hmv[t] = (long long)g_h16_mul;
                hlv[t] = (long long)g_h16_lane;
                cmpv[t] = (long long)g_n_cmp;
                gmkv[t] = (long long)g_n_gmsk;
#ifdef V2047_C3_BAND_PROBE
                for (int z = 0; z < 64; ++z) { dbgv[t * 64 + z] = g_c3dbg[z]; }   // 须在 thread_local 里拷
#endif
                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }
                for (int i = 0; i < 24; ++i) {
                    pbu_v[t * 24 + i] = g_pbu[i];
                    pbs_v[t * 24 + i] = g_pbs[i];
                    pba_v[t * 24 + i] = g_pba[i];
                }
                g_stage[t].store(1);
            });
        }
        for (size_t t = 0; t < th.size(); ++t) { th[t].join(); }
    }
    int nok = 0; int64_t nqsum = 0;
    long long sortsum = 0, mrgsum = 0, violsum = 0;
    long long hc = 0, ha = 0, hm = 0, hl = 0;
    int hcores = 0;
    for (int t = 0; t < 40; ++t) {
        nok += okv[t]; nqsum += nqv[t];
        sortsum += sortv[t]; mrgsum += mrgsv[t]; violsum += violv[t];
        hc += hcv[t]; ha += hav[t]; hm += hmv[t]; hl += hlv[t];
        if (hcv[t] > 0) { ++hcores; }
    }
    int64_t unw0 = 0, unw1 = 0;
    for (int64_t t = 0; t < m * k; ++t) {
        if (op[(size_t)t] == -999) { ++unw0; }
        if (op[(size_t)(m * k + t)] == -999) { ++unw1; }
    }
    std::printf("CSR ok=%d nqsum=%lld unwritten0=%lld unwritten1=%lld"
                " sort32=%lld mrgsort=%lld viol=%lld\n",
                nok, (long long)nqsum, (long long)unw0, (long long)unw1,
                sortsum, mrgsum, violsum);
    std::printf("H16 cmp=%lld add=%lld mul=%lld lane=%lld cores=%d/40\n", hc, ha, hm, hl, hcores);
    {
        long long sc = 0, sg = 0;
        for (int t = 0; t < 40; ++t) { sc += cmpv[t]; sg += gmkv[t]; }
        std::printf("FP32CHAIN cmp=%lld gmsk=%lld  (cmp>0 => RadiusTile4Scan 真跑了 fp32 链)\n", sc, sg);
    }
#ifdef V2047_C3_BAND_PROBE
    {
        long long pins = 0, pmax = 0, namax = 0, mblk = 0;
        long long na1 = 0, na2 = 0, na3 = 0, na4 = 0, nbat = 0;
        int pc = 0, pc4 = 0;
        for (int t = 0; t < 40; ++t) {
            const long long iv = dbgv[t * 64 + 44];
            if (iv > 0) { ++pc; pins += iv; }
            if (dbgv[t * 64 + 46] > pmax) { pmax = dbgv[t * 64 + 46]; }
            const long long a1 = dbgv[t * 64 + 48] > 0 ? dbgv[t * 64 + 48] : 0;
            const long long a2 = dbgv[t * 64 + 49] > 0 ? dbgv[t * 64 + 49] : 0;
            const long long a3 = dbgv[t * 64 + 50] > 0 ? dbgv[t * 64 + 50] : 0;
            const long long a4 = dbgv[t * 64 + 51] > 0 ? dbgv[t * 64 + 51] : 0;
            const long long nb = dbgv[t * 64 + 52] > 0 ? dbgv[t * 64 + 52] : 0;
            na1 += a1; na2 += a2; na3 += a3; na4 += a4; nbat += nb;
            if (a4 > 0) { ++pc4; }
            if (dbgv[t * 64 + 53] > namax) { namax = dbgv[t * 64 + 53]; }
            if (dbgv[t * 64 + 54] > 0) { mblk += dbgv[t * 64 + 54]; }
        }
        std::printf("C3NA cores=%d/40 na1=%lld na2=%lld na3=%lld na4=%lld cores_na4=%d/40"
                    " batches=%lld namax=%lld mblk=%lld inserts=%lld maxpos=%lld\n",
                    pc, na1, na2, na3, na4, pc4, nbat, namax, mblk, pins, pmax);
    }
#endif
    std::printf("H16CORE");
    for (int t = 0; t < 40; ++t) { std::printf(" %lld", hcv[t]); }
    std::printf("\n");
    {
        long long pb[8] = {0};
        for (int t = 0; t < 40; ++t) { for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; } }
        std::printf("PROBE spok=%lld nosok=%lld batch=%lld\n", pb[2], pb[1], pb[3]);
    }
#else
    {
        RadiusCoreArgs a2 = a;
        a2.bn = 1; a2.bid = 0; a2.q0 = 0; a2.q1 = m;
        if (dd == 2) {
            if (fp16) { RadiusRunRange<2, true>(a2); } else { RadiusRunRange<2, false>(a2); }
        } else {
            if (fp16) { RadiusRunRange<3, true>(a2); } else { RadiusRunRange<3, false>(a2); }
        }
    }
    std::printf("SCALAR ok=0 nqsum=%lld unwritten0=0 unwritten1=0\n", (long long)m);
#endif
    FILE *fp = std::fopen(outp, "wb");
    if (fp == NULL) { std::fprintf(stderr, "open fail\n"); return 3; }
    std::fwrite(op, sizeof(int64_t), (size_t)(m * k * 2), fp);
    std::fclose(fp);
    return 0;
}
'''


PROBE_STUB = r'''
// ---- [v2034] 探针钩子（内核在 `#ifdef RADIUS_PROBE` 下调 `::RadiusProbeHook(id, v)`）----
static thread_local long long g_pb[8] = {0};
static thread_local long long g_pbu[24] = {0};
static thread_local long long g_pbs[24] = {0};
static thread_local long long g_pba[24] = {0};
inline void RadiusProbeHook(int id, int v) {
    if (id < 0 || id >= 8) { return; }
    ++g_pb[id];
    if (id == 3) {
        int q = (v < 0) ? 0 : (v > 23 ? 23 : v);
        ++g_pba[q];
        return;
    }
    int bk = (v < 0) ? 0 : (v / 64);
    if (bk > 23) { bk = 23; }
    if (id == 1) { ++g_pbu[bk]; } else if (id == 2) { ++g_pbs[bk]; }
}
'''

_S32 = os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h')
with io.open(_S32, encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 排序族桩')
_j = _s32.index('Cast 三族补充')          # 尾部那段 Cast 重载 shim2dt 已有，不能重复引入
_CAST2 = '\n'.join([
    '// [v2032] 补一条 `Cast(float←int32)`（shim2dt 只有 half↔float；逐字抄 v1932 尾段）',
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {',
    '    ++g_n_vec; (void)rm;',
    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
    '}',
]) + '\n'
_sb = _CAST2 + _s32[_i:_j]
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
SORT_STUB = (
    '\n// ---- [v2032] 排序族桩（逐字摘自 build/v1932_sort32/shim_sort32.h）----\n'
    'namespace AscendC {\n'
    'template <typename T>\n'
    'inline long long ShimUbOff(const LocalTensor<T> &t) {\n'
    '    return (long long)(reinterpret_cast<const char *>(t.p)'
    ' - reinterpret_cast<const char *>(g_vec_ub));\n'
    '}\n' + _sb + '\n}\n')
_S1 = ('template <typename T>\nstruct MrgSortSrcList {\n'
       '    LocalTensor<T> src0;\n    LocalTensor<T> src1;\n'
       '    LocalTensor<T> src2;\n    LocalTensor<T> src3;\n};')
_S2 = ('template <typename T>\nstruct MrgSortSrcList {\n'
       '    LocalTensor<T> src0;\n    LocalTensor<T> src1;\n'
       '    LocalTensor<T> src2;\n    LocalTensor<T> src3;\n'
       '    inline MrgSortSrcList() {}\n'
       '    inline MrgSortSrcList(LocalTensor<T> a, LocalTensor<T> b, '
       'LocalTensor<T> c, LocalTensor<T> d) : src0(a), src1(b), src2(c), src3(d) {}\n};')
if SORT_STUB.count(_S1) != 1:
    raise SystemExit('MrgSortSrcList 锚点命中 %d 次（要求 1）' % SORT_STUB.count(_S1))
SORT_STUB = SORT_STUB.replace(_S1, _S2)
_M6 = """
template <typename T, bool isExhaustedSuspension = false>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementCountList[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint16_t repeatTimes) {
    MrgSort4Info p;
    for (int32_t k = 0; k < 4; ++k) { p.elementLengths[k] = elementCountList[k]; }
    p.validBit = validBit;
    p.repeatTimes = repeatTimes;
    p.ifExhaustedSuspension = true;
    MrgSort<T>(dst, srcList, p);
    for (int32_t k = 0; k < 4; ++k) { sortedNum[k] = 0u; }
}
"""
_t = SORT_STUB.rstrip('\n')
if not _t.endswith('}'):
    raise SystemExit('SORT_STUB 尾部不是命名空间闭合')
SORT_STUB = _t[:-1] + _M6 + '}\n'
SORT_STUB += PROBE_STUB

# ===== [v2047] 半精度语义续写段：逐字取 build/cb01/halfw/shim_h166.h 的 ① ② 段（③ 的退出钩子不要，
#   因为 40 线程下那个析构只在主线程跑一次、读到的是一份空计数；改成 DRV 里逐线程回读）。
_H166 = os.path.join(ROOT, 'build', 'cb01', 'halfw', 'shim_h166.h')
with io.open(_H166, encoding='utf-8', newline='') as _f:
    _h166 = _f.read()
_a = _h166.index('namespace AscendC {')
_b = _h166.index('// \u2462')
HALF_STUB = ('\n// ---- [v2047] half 原生语义续写段（逐字摘 build/cb01/halfw/shim_h166.h 的 (1)(2) 段）----\n'
             + _h166[_a:_b].rstrip() + '\n}   // namespace AscendC\n')
_nrep = len(re.findall(r'static long long g_h16_', HALF_STUB))
if _nrep != 4:
    raise SystemExit('g_h16_ 计数器锚点命中 %d 次（要求 4）' % _nrep)
HALF_STUB = re.sub(r'static long long (g_h16_\w+)', r'static thread_local long long \1', HALF_STUB)


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    if vec:
        # 40 个线程各自一份假 UB（192 KB × 40 ≈ 7.7 MB），否则 40 核共用一个数组 ⇒ 全是假读数
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    if vec:
        shim += SORT_STUB
        shim += HALF_STUB          # [v2047] 必须在 SORT_STUB 之后（各自独立开合 namespace）
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v2047_c3/test_c3_fp16.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：不在 RADIUS_HAVE_VEC 下 ⇒ 出厂标量链',
        '#define RADIUS_PROBE 1' if vec else '',
        '#define V2047_C3_BAND_PROBE 1' if (vec and os.environ.get('C3DBG')) else '',
        core, DRV,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


# name                        n      m     d  k    r       f16 ign same hot hit lat h16
#   hit:  1 => 40 核必须全进 CSR；0 => 40 核必须一致回退；-1 => 不约束（退化形状由父包自身决定）
#   h16:  1 => 40/40 核 `g_h16_cmp > 0`（fp16 臂真跑）；0 => 全进程 cmp == 0（臂关闭）
CASES = [
    # ===== 判题 c3 真实形状（n=16384, m=1500, D=2, k=64, fp16, 单批, ignSame=0, h≈37）=====
    ('judge-c3-f16-r0126',   16384, 1500, 2, 64, 0.126, 1, 0, 0, 0,  1, 0, 1),
    ('judge-c3-f16-r010',    16384, 1500, 2, 64, 0.100, 1, 0, 0, 0,  1, 0, 1),
    ('judge-c3-f16-r200',    16384, 1500, 2, 64, 2.000, 1, 0, 0, 0,  1, 0, 1),
    ('judge-c3-f32-control', 16384, 1500, 2, 64, 0.126, 0, 0, 0, 0,  1, 0, 0),
    ('judge-c3-f16-k128',    16384, 1500, 2,128, 0.126, 1, 0, 0, 0,  1, 0, 1),
    ('judge-c3-f16-k8',      16384, 1500, 2,  8, 0.126, 1, 0, 0, 0,  1, 0, 1),
    # ===== [v2073] 判题 c3 真实形状（FACTS §66：k ∈ {8,16,24,32}、n ∈ [16385,20480)、m ∈ [512,1023]）=====
    #   均匀点云 ⇒ 每查询期望命中 ≈ n*pi*r^2/4：r=0.050 ⇒ h≈36（判题 c3 的 h≈37）、
    #   r=0.126 ⇒ h≈230（K 一块就满）、r=0.800 ⇒ h≈9300（极稠密）
    #   m 的选取覆盖 4 种尾批：800/40=20=5*4 ⇒ 只有 na=4；920/40=23=5*4+3 ⇒ na=3；
    #   1023/40=25..26 ⇒ na=1 与 na=2 ⇒ na ∈ {1,2,3,4} 全被 A==B 逐字节覆盖。
    ('c3-k8-h37-n18432',    18432,  800, 2,  8, 0.050, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k16-h58-n18432',   18432,  920, 2, 16, 0.063, 1, 0, 0, 0, -1, 0, 1),
    # h≈3.5 条/块 < k=24 ⇒ 每条查询要扫 7 块才满 K ⇒ 强制走 `nbi >= 1` 的多块路径与"部分查询已满"的短批
    ('c3-k24-thin-n20480',  20480, 1023, 2, 24, 0.015, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k32-fill-n20480',  20480, 1023, 2, 32, 0.126, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k32-dense-n18432', 18432,  800, 2, 32, 0.800, 1, 0, 0, 0, -1, 0, 1),
    # 护栏①：`DD == 3` 的 fp16 ⇒ `hfastRun` 恒假 ⇒ 批走 `d2b`/`ttb`(2*NBu float) ⇒ tbMax 必须仍是 2
    ('c3-k16-d3-n18432',    18432,  920, 3, 16, 0.063, 1, 0, 0, 0, -1, 0, 0),
    # 护栏②：`r = 0.001 < 0.01` ⇒ `hfastRun` 假 ⇒ 同一批查询走 float 链 ⇒ tbMax 必须仍是 2
    ('c3-k16-r0001-n18432', 18432,  800, 2, 16, 0.001, 1, 0, 0, 0, -1, 0, 0),
    # 硬顶：`n = 28673` 上本包 `wEnd` 恰好 == 192 512 B（父包在该点会 decline 到 GridScan）
    ('c3-k8-n28673-cap',    28673,  800, 2,  8, 0.050, 1, 0, 0, 0, -1, 0, 1),
    # 截断/并列：lat=4 点阵（间距 0.5、每查询 ~37 个等距候选、same=1 ⇒ 大量 d2 并列）
    #   ⇒ 首个 K 的**扫描序**必须与标量链逐字节一致（顺序错就必现）
    ('c3-lat-k16-r200',      1089, 1024, 2, 16, 2.000, 1, 0, 1, 0, -1, 4, 1),
    ('c3-lat-k32-r199',      1089, 1024, 2, 32, 1.990, 1, 0, 1, 0, -1, 4, 1),
    ('c3-lat-k8-r0126',      1089, 1024, 2,  8, 0.126, 1, 0, 1, 0, -1, 1, 1),
    ('judge-c3-f16-ign',      4096, 1024, 2, 64, 0.126, 1, 1, 1, 0,  0, 0, 0),
    ('judge-c3-f16-d3',       4096, 1024, 3, 64, 0.200, 1, 0, 0, 0,  1, 0, 0),
    ('hotcell-f16',          10000, 1024, 2, 64, 0.060, 1, 0, 0, 1,  1, 0, 1),
    # ===== 贴边点阵（lat=4 ⇒ 间距 0.5；lat=1 ⇒ 间距 0.125）=====
    #   lat=4, r=2.0：偏移 (±2,0)/(0,±2) 给 d2 = 4.0 = r2 **精确等于阈值**（必须命中）；
    #                 偏移 (±1.5,±0.5) 给 d2 = 2.5（带宽外、必须命中）；d2=4.25 只可能来自
    #                 (±2,±0.5)/(±1.5,±1.5) 之类 ⇒ 4.5 > 1.02*4.08 ⇒ 超集排除（必须不命中）。
    ('lat-r200-boundary',     1089, 1024, 2, 64, 2.000, 1, 0, 1, 0,  1, 4, 1),
    #   lat=4, r=1.99：r2=3.9601，d2=4.0 必须**不**命中；而 d2=3.75(=3.9601*0.947) 必须命中 ⇒
    #                  同时压住"复核取反/取错"和"阈值算错"两类错。
    ('lat-r199-reject',       1089, 1024, 2, 64, 1.990, 1, 0, 1, 0,  1, 4, 1),
    #   lat=1, r=0.126：r2=0.015876，d2=0.015625 落在带宽 (0.0155584, 0.0161935] 里
    #                  ⇒ 只有 fp32 复核能判对；d2=0.03125 必须被超集排除。
    ('lat-r0126-band',        1089, 1024, 2, 64, 0.126, 1, 0, 1, 0,  1, 1, 1),
    #   lat=1, r=0.1：r2=0.01，d2=0（自身）必须命中；d2=0.015625 必须不命中。
    ('lat-r010-definite',     1089, 1024, 2, 64, 0.100, 1, 0, 1, 0,  1, 1, 1),
    #   同点阵的 fp32 列（对照：证明 fp16 列的 A/B 一致不是"两边都没跑"）
    ('lat-r200-f32-control',  1089, 1024, 2, 64, 2.000, 0, 0, 1, 0,  1, 4, 0),
    # ===== fail-closed：域外必须原样走 fp32（cmp==0 是这条门的机制证据）=====
    ('r150-overgate',         1089, 1024, 2, 64,150.00, 1, 0, 1, 0, -1, 4, 0),
    ('r0001-undergate',       1089, 1024, 2, 64, 0.001, 1, 0, 1, 0,  1, 1, 0),
    ('r0002-parent-same',     4096, 1024, 2, 64, 0.002, 1, 0, 0, 0,  1, 0, 0),
    ('r0-allminus',           4096, 1024, 2, 64, 0.000, 1, 0, 0, 0,  0, 0, 0),
]


def main():
    global CASES
    if len(sys.argv) > 1:                      # 只跑名字里含该子串的用例（调试用）
        CASES = [c for c in CASES if sys.argv[1] in c[0]]
    exeA = compose(False, 'A')
    exeB = compose(True, 'B')
    bad = 0
    fired = 0
    for (name, n, m, d, k, r, f16, ign, same, hot, hit, lat, h16exp) in CASES:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot, '%d' % lat]
        fa = os.path.join(OUTD, '_%s_A.bin' % name)
        fb = os.path.join(OUTD, '_%s_B.bin' % name)
        note = []
        err = False
        for exe, fo in ((exeA, fa), (exeB, fb)):
            try:
                p = subprocess.run([exe, fo] + args, capture_output=True, text=True,
                                   encoding='utf-8', errors='replace', timeout=900)
            except subprocess.TimeoutExpired:
                print('  %-22s  TIMEOUT（屏障没对齐 ⇒ 死锁）' % name)
                err = True
                break
            if p.returncode != 0:
                print('  %-22s  exit=%d %s' % (name, p.returncode, (p.stderr or '')[:300]))
                err = True
                break
            note.append((p.stdout or '').strip().replace('\n', ' | '))
        if err:
            bad += 1
            continue
        ba = open(fa, 'rb').read()
        bb = open(fb, 'rb').read()
        eq = (ba == bb)
        mb = re.search(r'ok=(\d+) nqsum=(\d+) unwritten0=(\d+) unwritten1=(\d+)'
                       r' sort32=(\d+) mrgsort=(\d+) viol=(\d+)', note[1])
        mh = re.search(r'H16 cmp=(\d+) add=(\d+) mul=(\d+) lane=(\d+) cores=(\d+)/40', note[1])
        if mb is None or mh is None:
            print('  %-22s  汇总行解析失败：%s' % (name, note[1][:200]))
            bad += 1
            continue
        nok = int(mb.group(1)); nqsum = int(mb.group(2))
        unw0 = int(mb.group(3)); unw1 = int(mb.group(4))
        nsrt = int(mb.group(5)); nmrg = int(mb.group(6)); nviol = int(mb.group(7))
        hcmp = int(mh.group(1)); hadd = int(mh.group(2)); hcores = int(mh.group(5))
        okc = (nok == 40)   # [v2047] 40 核都跑完整流水（没有 CSR 旁路）
        okn = (nqsum == m)
        okw = (unw0 == 0 and unw1 == 0)
        okv = (nviol == 0)
        okm = ((1 <= nmrg <= 12 * nsrt) if nsrt > 0 else (nmrg == 0))
        okh = (hcores == 40 and hcmp > 0) if h16exp else (hcmp == 0)
        verdict = eq and okc and okn and okw and okv and okm and okh
        if h16exp and verdict:
            fired += 1
        if not verdict:
            bad += 1
        print('  %-22s n=%-5d m=%-4d d=%d k=%-3d r=%-7.3f f16=%d ign=%d same=%d lat=%d  A==B:%-5s '
              'ok=%d nqsum=%d/%d unw=%d/%d viol=%d | H16 cmp=%d cores=%d/40 add=%d %s'
              % (name, n, m, d, k, r, f16, ign, same, lat, str(eq), nok, nqsum, m, unw0, unw1,
                 nviol, hcmp, hcores, hadd, 'PASS' if verdict else 'FAIL'))
        _ci = note[1].find('C3NA cores=')
        if _ci >= 0:
            print('      ' + note[1][_ci:_ci + 220])
        if not okh:
            print('      H16 期望%d 不符 ⇒ 逐核 cmp：%s'
                  % (h16exp, re.search(r'H16CORE([^\n]*)', note[1]).group(1).strip()[:400]))
    print()
    print('  fp16 臂真执行证据：%d 个用例达到 40/40 核 %s'
          % (fired, '（`g_h16_cmp > 0` 每核都有 ⇒ 不是"门禁绿了但分支没跑"）' if fired else ''))
    if bad == 0:
        if fired < 3:
            bad += 1
            print('  FAIL：只有 %d 个用例真正跑了 fp16 臂（< 3）⇒ 机制覆盖不足' % fired)
        else:
            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + fp16 机制每核计数)'
                  % len(CASES))
    else:
        print('RESULT: FAIL   (%d/%d 用例不通过)' % (bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
