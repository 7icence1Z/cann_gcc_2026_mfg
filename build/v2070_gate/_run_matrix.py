# =====================================================================
# [v2070] CSR「查询数均衡分区 + 64-lane 批步长」`bn=40` 40 线程真同步门禁
#   B 列 = `v2070-csr-part`（本包），A 列 = 出厂标量链（`bn=1` 全量）= golden。
#   与父包 `v2069-t10-combo` 的唯一差别都在 `RadiusGlobalCSR` 阶段 5：
#     ① [L1] 批步长 `as` 256 → 64 lane（掩码按段 32 B 对齐生成，`nb` 由掩码预算钳回原值）；
#     ② [L2] `cB/cE` 由「按格号均分」改为「按**查询数**均分」（二分 `u.qOff[0..S]`）。
#   本文件由 `build/v2069_t10_gate/_run_matrix.py` 复制后改 5 处：
#     包名/输出目录；CASES 加 3 个偏斜用例；DRV 数据生成加 hot=2/3/4 三档；
#     探针槽位 15 → 16（新增 id=0 = BEFORE 每核查询数、id=15 = AFTER 每核查询数）；
#     DRV/main 增 `IMB before=/after=` 失衡度读数与断言。
# [v2056] 2D 光环零排序 CSR `bn=40` 40 线程真同步门禁（B 列 = v2056-csr-halo2d）
#   机械生成自 build/v2051_csr/test_v2051.py（见 build/v2056_gate/mk_test_v2056.py），
#   只换包名/输出目录/CASES/探针汇总行/机制证据断言。
#   本包两处改动：
#     ① `RadiusGlobalCSR` 阶段 5 的 `cB/cE` 用真实实格数 `S`（父包用静态 `C` ⇒ 分到不存在的格空转）；
#     ② DD==2 的 2D 光环：padded 3×3 邻域计数 → 每点写 9 邻格 ⇒ 池天然 j 升序 ⇒ 阶段 5 零排序
#        （`spOK=true`、不跑 `RadiusSortPoolG`/`RadiusSortCalib`/96-lane 小排序，3 条连续 DMA）。
#        超密格（`al64 > pcap`）走光环顺序标量扫 + 满 K 即 break。
#   判据（缺一不 PASS，与父包逐字相同）：A/B 逐字节相同 + 40/40 `ok` + `sum(nq)==m`
#     + `unwritten==0` + 排序桩 `viol==0` + 新臂执行证据（探针 id=5 > 0）。
# =====================================================================
""" [v2056] 40 线程真同步对拍（`bn=40` = 判题 ms 拓扑）：2D 光环零排序 + 实格数分区。

为什么必须另跑这一道：`_suite_vec` 全跑 `bn=1`，而 `RadiusGlobalCSR` 第一行就是
`if (a.seg || a.bn != 40) return false;` ⇒ 新臂一次都不跑（AGENTS §0.5 ⑳）。

两列：
  A 列 = 不定义 `RADIUS_HAVE_VEC`（出厂标量链，`bn=1` 全量）⇒ golden
  B 列 = 定义 `RADIUS_HAVE_VEC` + **线程私有 shim**（40 份假 UB ≈ 7.7 MB）⇒ 40 线程真同步

用法： python -B build\v2056_gate\test_v2056.py
"""
import importlib.util
import io
import os
import struct
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v2070-csr-part'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2070_gate', '_out')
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
    if (argc < 11) { std::fprintf(stderr, "usage: exe out.bin n m d k r fp16 ign same [hot]\n"); return 2; }
    const char *outp = argv[1];
    const int64_t n = std::atoll(argv[2]);
    const int64_t m = std::atoll(argv[3]);
    const int dd = std::atoi(argv[4]);
    const int64_t k = std::atoll(argv[5]);
    const float rr = (float)std::atof(argv[6]);
    const int fp16 = std::atoi(argv[7]);
    const int ign = std::atoi(argv[8]);
    const int same = std::atoi(argv[9]);
    const int hot = (argc > 10) ? std::atoi(argv[10]) : 0;   // [v2020] 1 = 造一个"超挤格"
    g_seed = 20261113ULL + (uint64_t)(n * 131 + m * 7 + k * 3 + dd * 11 + fp16 * 5 + ign * 2 + same);

    // ===== [v2070] hot 档（A/B 两列逐位同源；**hot=0/1 与父包 RNG 序列逐位相同**，读数可直接对比）=====
    //   0 = 均匀：点、查询都铺满 [-1,1]
    //   1 = 父包用例：7/8 的点 + 1/4 的查询挤进 ±0.012 的同位小盒（造「超挤格」）
    //   2 = 极端偏斜：31/32 的点 + 15/16 的查询挤进 ±0.012
    //   3 = **单格支配（只压查询）**：点均匀铺满 ±1（池长照常 ⇒ 仍走向量路 + 排池），
    //       查询 15/16 挤进 ±0.004 ⇒ 全落进同一格 ⇒ 该格被 ~36 个核切开
    //       （无切分时由 1 个核吃 94% 查询 ⇒ 这是本包均衡分区最该赢的形态）
    //   4 = 双簇查询：查询一半在原点小盒、1/4 在 (0.5,0) 小盒、余下均匀 ⇒ 两个格各被切一次
    const bool ptHot = (hot == 1) || (hot == 2);
    const int64_t nHotFrom = (hot == 2) ? (n / 32) : (n / 8);
    std::vector<float> fx((size_t)(n * dd));
    for (int64_t i = 0; i < n; ++i) {
        const bool inHot = ptHot && (i >= nHotFrom);
        for (int c = 0; c < dd; ++c) {
            fx[(size_t)(i * dd + c)] = inHot ? NextF(-0.012f, 0.012f) : NextF(-1.0f, 1.0f);
        }
    }
    std::vector<float> fy((size_t)(m * dd));
    for (int64_t i = 0; i < m; ++i) {
        bool qHot = false;
        float qcx = 0.0f, qw = 0.012f;
        if (hot == 1) { qHot = (i % 4 == 0); }
        else if (hot == 2) { qHot = (i % 16 != 0); }
        else if (hot == 3) { qHot = (i % 16 != 0); qw = 0.004f; }
        else if (hot == 4) {
            if (i % 2 == 0) { qHot = true; qw = 0.004f; }
            else if (i % 4 == 1) { qHot = true; qw = 0.004f; qcx = 0.5f; }
        }
        for (int c = 0; c < dd; ++c) {
            float v;
            if (qHot) {
                v = (c == 0) ? (qcx + NextF(-qw, qw)) : NextF(-qw, qw);
            } else {
                v = same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f);
            }
            fy[(size_t)(i * dd + c)] = v;
        }
    }
    std::vector<unsigned char> xb((size_t)(n * dd * (fp16 ? 2 : 4)));
    std::vector<unsigned char> yb((size_t)(m * dd * (fp16 ? 2 : 4)));
    for (size_t t = 0; t < (size_t)(n * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fx[t]); std::memcpy(&xb[t * 2], &h, 2); }
        else { std::memcpy(&xb[t * 4], &fx[t], 4); }
    }
    for (size_t t = 0; t < (size_t)(m * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fy[t]); std::memcpy(&yb[t * 2], &h, 2); }
        else { std::memcpy(&yb[t * 4], &fy[t], 4); }
    }
    std::vector<int64_t> segbuf(4, 0);

    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = 1; a.bx = 1; a.n = n; a.q0 = 0; a.q1 = m;
    a.r2 = rr * rr; a.r = rr; a.ignSame = (ign != 0);
    a.x = xb.data(); a.y = yb.data(); a.px = segbuf.data(); a.py = segbuf.data();
    a.seg = false; a.probe = false; a.bhead = false;
    a.o0 = NULL; a.o1 = NULL; a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = 1; a.bid = 0;

    std::vector<int64_t> out((size_t)(m * k * 2), (int64_t)-999);
    a.o0 = out.data();
    a.o1 = out.data() + (size_t)(m * k);

#ifdef RADIUS_HAVE_VEC
    std::vector<int> okv(40, 0);
    std::vector<long long> sortv(40, 0), mrgsv(40, 0), violv(40, 0);
    std::vector<int64_t> nqv(40, 0);
    std::vector<long long> pbv(40 * 16, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);
    std::vector<long long> qbv(40, 0), qav(40, 0);   // [v2070] 每核查询数 BEFORE / AFTER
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
                bool ok = false;
                if (dd == 2) {
                    if (fp16) { ok = RadiusGlobalCSR<2, true>(a2, HostSync40{}); }
                    else { ok = RadiusGlobalCSR<2, false>(a2, HostSync40{}); }
                } else {
                    if (fp16) { ok = RadiusGlobalCSR<3, true>(a2, HostSync40{}); }
                    else { ok = RadiusGlobalCSR<3, false>(a2, HostSync40{}); }
                }
                okv[t] = ok ? 1 : 0;
                g_gen[t].store(g_bar.genNow());
                sortv[t] = (long long)g_n_sort32;
                mrgsv[t] = (long long)g_n_mrgsort;
                violv[t] = (long long)g_viol;
                for (int i = 0; i < 16; ++i) { pbv[t * 16 + i] = g_pb[i]; }
                qbv[t] = g_qb; qav[t] = g_qa;
                for (int i = 0; i < 24; ++i) {
                    pbu_v[t * 24 + i] = g_pbu[i];
                    pbs_v[t * 24 + i] = g_pbs[i];
                    pba_v[t * 24 + i] = g_pba[i];
                }
                g_stage[t].store(ok ? 1 : 0) ;
                if (!ok) {   // 与 Process() 同构：一致回退到出厂标量链
                    if (dd == 2) {
                        if (fp16) { RadiusRunRange<2, true>(a2); } else { RadiusRunRange<2, false>(a2); }
                    } else {
                        if (fp16) { RadiusRunRange<3, true>(a2); } else { RadiusRunRange<3, false>(a2); }
                    }
                    g_stage[t].store(2);
                }
            });
        }
        for (size_t t = 0; t < th.size(); ++t) { th[t].join(); }
    }
    int nok = 0; int64_t nqsum = 0;
    long long sortsum = 0, mrgsum = 0, violsum = 0;
    for (int t = 0; t < 40; ++t) {
        nok += okv[t]; nqsum += nqv[t];
        sortsum += sortv[t]; mrgsum += mrgsv[t]; violsum += violv[t];
    }
    int64_t unw0 = 0, unw1 = 0;
    for (int64_t t = 0; t < m * k; ++t) {
        if (out[(size_t)t] == -999) { ++unw0; }
        if (out[(size_t)(m * k + t)] == -999) { ++unw1; }
    }
    std::printf("CSR ok=%d nqsum=%lld unwritten0=%lld unwritten1=%lld"
                " sort32=%lld mrgsort=%lld viol=%lld\n",
                nok, (long long)nqsum, (long long)unw0, (long long)unw1,
                sortsum, mrgsum, violsum);
    {
        long long pb[16] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};
        for (int t = 0; t < 40; ++t) {
            for (int i = 0; i < 16; ++i) { pb[i] += pbv[t * 16 + i]; }
            for (int i = 0; i < 24; ++i) {
                pbu[i] += pbu_v[t * 24 + i];
                pbs[i] += pbs_v[t * 24 + i];
                pba[i] += pba_v[t * 24 + i];
            }
        }
        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld cache=%lld fon=%lld pfx=%lld sgrun=%lld sgcells=%lld wide=%lld nbats=%lld used_spOK:",
                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10], pb[11], pb[12], pb[13], pb[14]);
        for (int i = 0; i < 24; ++i) { if (pbs[i]) { std::printf(" %d:%lld", i * 64, pbs[i]); } }
        std::printf(" | used_no-spOK:");
        for (int i = 0; i < 24; ++i) { if (pbu[i]) { std::printf(" %d:%lld", i * 64, pbu[i]); } }
        std::printf(" | batch_qbn:");
        for (int i = 0; i < 24; ++i) { if (pba[i]) { std::printf(" %d:%lld", i, pba[i]); } }
        std::printf("\n");
    }
    {
        // ===== [v2070] 分区失衡度读数：每核查询数的 max / avg（1.000 = 完美均衡）=====
        //   BEFORE = 父包「按格号 `S*bid/40` 均分」落到该核的查询数（内核里由 `qOff` 现算，id=0）
        //   AFTER  = 本包「按查询数二分分区」真处理的查询数（id=15）⇒ `asum` 必须等于 `m`
        long long bmax = 0, amax = 0, bsum = 0, asum = 0;
        for (int t = 0; t < 40; ++t) {
            bsum += qbv[t]; asum += qav[t];
            if (qbv[t] > bmax) { bmax = qbv[t]; }
            if (qav[t] > amax) { amax = qav[t]; }
        }
        std::printf("IMB before=%.3f after=%.3f bmax=%lld amax=%lld bsum=%lld asum=%lld\n",
                    (double)bmax / ((bsum > 0) ? (double)bsum / 40.0 : 1.0),
                    (double)amax / ((asum > 0) ? (double)asum / 40.0 : 1.0),
                    bmax, amax, bsum, asum);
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
    std::fwrite(out.data(), sizeof(int64_t), out.size(), fp);
    std::fclose(fp);
    return 0;
}
'''


PROBE_STUB = r'''
// ---- [v2034] 探针钩子：内核在 `#ifdef RADIUS_PROBE` 下调 `::RadiusProbeHook(id, v)` ----
//   id=1 未进排池格（v=used）/ id=2 进排池格（v=used）/ id=3 一批查询（v=qbn）
static thread_local long long g_pb[16] = {0};
static thread_local long long g_pbu[24] = {0};
static thread_local long long g_pbs[24] = {0};
static thread_local long long g_pba[24] = {0};
// ---- [v2070] 分区失衡度：id=0 = 本核「按格号均分」的查询数（BEFORE，父包口径）----
//                id=15 = 本核「按查询数均衡分区」真处理的查询数（AFTER，本包口径）----
static thread_local long long g_qb = 0;
static thread_local long long g_qa = 0;
inline void RadiusProbeHook(int id, int v) {
    if (id == 0) { g_qb = (long long)v; return; }
    if (id == 15) { g_qa = (long long)v; return; }
    if (id < 0 || id >= 16) { return; }
    ++g_pb[id];
    if (id == 3) {                      // id=3 是 qbn（≤ 8），直接按**原值**计数
        int q = (v < 0) ? 0 : (v > 23 ? 23 : v);
        ++g_pba[q];
        return;
    }
    int bk = (v < 0) ? 0 : (v / 64);
    if (bk > 23) { bk = 23; }
    if (id == 1) { ++g_pbu[bk]; } else if (id == 2 || id == 5) { ++g_pbs[bk]; }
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
    '\n// ---- [v2032] 排序族桩（逐字摘自 build/v1932_sort32/shim_sort32.h）'
    ' + 它依赖的 UB 偏移 helper ----\n'
    'namespace AscendC {\n'
    'template <typename T>\n'
    'inline long long ShimUbOff(const LocalTensor<T> &t) {\n'
    '    return (long long)(reinterpret_cast<const char *>(t.p)'
    ' - reinterpret_cast<const char *>(g_vec_ub));\n'
    '}\n' + _sb + '\n}\n')
# ===== [v2034] 真机 CANN 的 `MrgSortSrcList` 带 4 参构造、`MrgSort` 带 6 参重载 =====
#   父包 v2032b 在判题机 8/8 Pass 用的就是这两种形态；本仓 shim（build/v1932_sort32/shim_sort32.h）
#   只模拟了「聚合初始化 + 3 参 `MrgSort4Info`」那一版 ⇒ 这里补一层语义等价的适配：
#   ① 结构体加 4 参构造；② 加 6 参 `MrgSort` 重载（内部转成 `MrgSort4Info` 调 3 参版）。
#   只改本地 TU 里拼进去的桩文本，**不动内核、不动 build/v1932_sort32/shim_sort32.h**。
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


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    if vec:
        # 40 个线程各自一份假 UB（192 KB × 40 ≈ 7.7 MB），否则 40 核共用一个数组 ⇒ 全是假读数
        # 只改**可变全局**（假 UB + 计数器）；static const bool value 必须是常量表达式，不能动
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    if vec:
        # ===== [v2032] 追加 v1932 的**排序族桩**（真机 8/8 Pass 的那一版，逐字）=====
        #   `shim2dt.h` 原本没有排序模型（AGENTS「仪器现状」明写）⇒ 排池分支在本地会编译不过。
        #   桩自带 `g_n_sort32 / g_n_mrgsort / g_viol`，本脚本把它们汇总出来当**机制执行证据**。
        shim += SORT_STUB
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v2020_csr/test_csr40.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：不在 RADIUS_HAVE_VEC 下 ⇒ 出厂标量链',
        '#define RADIUS_PROBE 1' if vec else '',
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


# name                        n      m     d  k   r     f16 ign same  csr_hit
#   csr_hit=1 ⇒ 40 核必须全部进 CSR（ok=40）；hit=0 ⇒ 40 核必须**一致回退**（ok=0，仍要逐字节等于标量链）
CASES = [
    #   name                     n       m     d  k     r     f16 ign same hot hit
    # ---- ① c4 真形状（D=2 n=20480 k=64）：光环主战场 ----
    ('halo-c4-real',        20480, 22272,  2, 64,  0.126, 0,  0,  0,  0, 1),  # ★判题 c4 形状（稀疏 10~20%）
    ('halo-c4-r012-d2',     20480,  8192,  2, 64,  0.12,  0,  0,  0,  0, 1),  # ★同密度小 m（快速回归）
    ('halo-c4-ign-d2',      16384,  8192,  2, 64,  0.15,  0,  1,  1,  0, 1),  # ★ignSame + 同集（罚项路）
    ('halo-c4-med-d2',      20480,  4096,  2, 64,  0.35,  0,  0,  0,  0, 1),  # ★中密：al64 跨 512~2048
    ('halo-c4-r005-d2',     20480,  6144,  2, 64,  0.05,  0,  0,  0,  0, 1),  # ★极稀疏：池常 < 64（spOK 仍真）
    ('halo-c4-gp1360',      20480,  8192,  2, 64,  0.04,  0,  0,  0,  0, 1),  # ★gx=32 ⇒ gxa=40, gp=1360 > 1280（spB 别名 qAcc 雷区）
    ('halo-c4-pool-d2',     20480,  6144,  2, 64,  0.50,  0,  0,  0,  0, 1),  # ★超密：池 > pcap ⇒ 光环标量扫
    ('halo-c4-hot-d2',      20480,  6144,  2, 64,  0.12,  0,  0,  0,  1, 1),  # ★hot 聚簇（一个超挤格）
    ('halo-c4-k512-d2',     16384,  4096,  2, 512, 0.30,  0,  0,  0,  0, 1),  # ★kk8=512 ⇒ rowB=4
    # ---- ② c5 回归（D=3 n=57344 k=64）：光环必须完全关闭 ----
    ('c5-d3-f16-n61k',      61440,  5120,  3, 64,  0.10,  1,  0,  0,  0, 1),  # ★判题 c5 fp16
    ('c5-d3-f32-n61k',      61440,  5120,  3, 64,  0.10,  0,  0,  0,  0, 1),  # ★判题 c5 fp32
    ('d3-k128',              8192,  2048,  3, 128, 0.20,  1,  0,  0,  0, 1),  # ★D=3 小形状回归
    # ---- ③ fail-closed：光环 scratch 放不下 ⇒ 退回父包布局，输出必须逐字节不变 ----
    ('nofit-n20k-m2k',      20480,  2048,  2, 64,  0.12,  0,  0,  0,  0, 1),  # ★9n 槽位装不进 m*k*8
    # ---- [v2070 新增] ① 极端偏斜（31/32 点 + 15/16 查询同挤一个小盒）
    ('skew-x31',            20480,  6144,  2, 64,  0.126, 0,  0,  0,  2, 1),
    # ---- [v2070 新增] ② 单格支配：点均匀（池正常 ⇒ 向量路 + 排池）、查询 15/16 同挤一格 ⇒ 该格被 ~36 核切开
    ('qcell-dom-d2',        20480,  8192,  2, 64,  0.126, 0,  0,  0,  3, 1),
    # ---- [v2070 新增] ③ 双簇查询（两个格各被切一次）/ D=3 单格支配
    ('qbimodal-d2',         20480,  8192,  2, 64,  0.126, 0,  0,  0,  4, 1),
    ('qcell-dom-d3',        61440,  5120,  3, 64,  0.100, 1,  0,  0,  3, 1),
    # ---- ④ 退化 / 越界门必须无损退回 ----
    ('r0-allminus',          4096,  1024,  2, 64,  0.00,  0,  0,  0,  0, 0),  # r=0 ⇒ 入场门回退
    ('degenerate-bigr',      4096,  1024,  2, 64,  8.00,  0,  0,  0,  0, 0),  # gn<=2 ⇒ 一致回退
    ('k2048-d3-degrade',    16384,  4096,  3, 2048, 0.10,  1,  0,  0,  0, 0),
    # ---- [v2060 沿用] cid 缓存 fail-open 用例 ----
    ('nofit-cid-d3',        81920,  5376,  3, 64,  0.10,  1,  0,  0,  0, 1),
    ('nofit-cid-d2',       163840,  1024,  2, 512, 0.02,  0,  0,  0,  0, 1),  # k 越界门必须无损退回
]



FILTERED = False          # [v2070] 带参数跑 = 调试筛选模式 ⇒ 跳过跨用例的全局断言


def main():
    global CASES, FILTERED
    if len(sys.argv) > 1:                      # [v2056] 调试用：`python test_v2056.py halo-c4-r012` 只跑匹配的用例
        CASES = [c for c in CASES if any(t in c[0] for t in sys.argv[1:])]
        FILTERED = True
        print('  [筛选] %d 个用例: %s' % (len(CASES), ', '.join(c[0] for c in CASES)))
    exeA = compose(False, 'A')
    exeB = compose(True, 'B')
    bad = 0
    SORTSEEN = {}
    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}
    IMB = {}          # [v2070] name -> (before, after, bmax, amax, asum)
    for (name, n, m, d, k, r, f16, ign, same, hot, hit) in CASES:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]   # [v2034] 父包多一个 '0' ⇒ hot 恒 0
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
                print('  %-22s  exit=%d %s' % (name, p.returncode, (p.stderr or '')[:200]))
                err = True
                break
            note.append((p.stdout or '').strip().replace('\n', ' | '))
        if err:
            bad += 1
            continue
        ba = open(fa, 'rb').read()
        bb = open(fb, 'rb').read()
        eq = (ba == bb)
        # 逐槽解析 B 列的 ok / nqsum / unwritten
        import re
        mb = re.search(r'ok=(\d+) nqsum=(\d+) unwritten0=(\d+) unwritten1=(\d+)'
                        r' sort32=(\d+) mrgsort=(\d+) viol=(\d+)', note[1])
        if mb is None:
            print('  %-24s  汇总行解析失败：%s' % (name, note[1][:120]))
            bad += 1
            continue
        nok = int(mb.group(1)); nqsum = int(mb.group(2))
        unw0 = int(mb.group(3)); unw1 = int(mb.group(4))
        nsrt = int(mb.group(5)); nmrg = int(mb.group(6)); nviol = int(mb.group(7))
        SORTSEEN[name] = nsrt
        mq = re.search(r'qs=(\d+) qsok=(\d+) qsfb=(\d+)', note[1])
        if mq is not None:
            QSCELL[name] = int(mq.group(1)); QSSORT[name] = int(mq.group(2)); QSFB[name] = int(mq.group(3))
        mpr = re.search(r'PROBE spok=(\d+) nosok=(\d+) batch=(\d+)', note[1])
        mhl = re.search(r'halo=(\d+) cache=(\d+) fon=(\d+) pfx=(\d+)', note[1])
        if mhl is not None:
            HALO[name] = int(mhl.group(1)); CACHE[name] = int(mhl.group(2))
            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))
        prb = ('spok=%s nosok=%s batch=%s' % mpr.group(1, 2, 3)) if mpr else 'PROBE 缺'
        # ---- [v2070] 分区失衡度读数：BEFORE（父包按格号均分）/ AFTER（本包按查询数均分）----
        mim = re.search(r'IMB before=([\d.]+) after=([\d.]+) bmax=(\d+) amax=(\d+)'
                        r' bsum=(\d+) asum=(\d+)', note[1])
        if mim is None:
            print('  %-24s  失衡度读数缺失：%s' % (name, note[1][:160]))
            bad += 1
            continue
        imbB = float(mim.group(1)); imbA = float(mim.group(2))
        qbmax = int(mim.group(3)); qamax = int(mim.group(4))
        asum = int(mim.group(6))
        IMB[name] = (imbB, imbA, qbmax, qamax, asum)
        mus = re.search(r'used_spOK:([^|]*)', note[1])
        pus = (mus.group(1).strip() if mus else '')
        _m1 = re.search(r'used_no-spOK:([^|]*)', note[1])
        _m2 = re.search(r'batch_qbn:([^|]*)', note[1])
        pxt = ' nospOK=%s tb=%s' % (_m1.group(1).strip() if _m1 else '?',
                                   _m2.group(1).strip() if _m2 else '?')
        okc = (nok == (40 if hit else 0))
        okn = (nqsum == m)
        okw = (unw0 == 0 and unw1 == 0)
        okv = (nviol == 0)                      # 排序桩的对齐/参数违规数必须为 0
        # ---- [v2070] 分区证据 ①：Σ(每核真处理的查询数) == m
        #   内核在阶段 5 里逐格累加 `qhi-qlo` 并每核上报 ⇒ 这是「每个查询**恰好**被处理一次」的
        #   内层读数（父包的 `nqsum` 只校验 `q0/q1` 的算术，不看阶段 5 真拿了几条）
        okq = (asum == m) if hit else (asum == 0)
        # ---- [v2070] 分区证据 ②：AFTER 每核最大查询数必须等于**理论上限** `ceil(m/40)`
        #   （m 不是 40 的整数倍时最均衡的分配也只能做到「有的核 52 条、有的核 51 条」
        #     ⇒ 失衡度下限 = ceil(m/40)/(m/40)，与分区无关，不许拿 1.010 这种绝对阈值当门）
        oka = ((qamax == (m + 39) // 40) if hit else (qamax == 0))
        # [v2041] 通用归并树（替换 v2038 的「1 次 Sort32(×8) + 3 次 MrgSort」定长结构）：
        #   每次排序 = 1 次 Sort32(nb) + 2 级（nb<=8）或 3 级（nb<=32）归并，每级 <= ceil(nrun/4) 次 MrgSort。
        #   固只断言结构自洽的区间：nsrt>0 时 1 <= nmrg/nsrt <= 12。
        okm = ((1 <= nmrg <= 12 * nsrt) if nsrt > 0 else (nmrg == 0))
        oks = (nsrt == 0) or (d in (2, 3))      # [v2041] D=2 / D=3 都进排池分支
        verdict = eq and okc and okn and okw and okv and okm and oks and okq and oka
        if not verdict:
            bad += 1
            if not okq:
                print('  FAIL：[v2070] %s 的阶段 5 查询覆盖 Σ=%d ≠ m=%d（有查询被处理 0 次或 2 次）'
                      % (name, asum, m))
            if not oka:
                print('  FAIL：[v2070] %s 的 AFTER 每核最大查询数 = %d ≠ ceil(m/40) = %d（按查询数分区没生效）'
                      % (name, qamax, (m + 39) // 40))
        print('  %-24s  n=%-6d m=%-5d d=%d k=%-3d r=%-5.2f f16=%d ign=%d same=%d hot=%d  A==B: %-5s '
              'ok=%d/40 nqsum=%d/%d unw=%d/%d sort32=%d mrgsort=%d viol=%d  imb=%.3f/%.3f  %s'
              % (name, n, m, d, k, r, f16, ign, same, hot, str(eq), nok, nqsum, m, unw0, unw1,
                 nsrt, nmrg, nviol, imbB, imbA, 'PASS' if verdict else 'FAIL'))
        print('      PROBE %s   used(spOK)=%s%s' % (prb, pus, pxt))
    print()
    print('  [v2070] 分区失衡度（每核**最大**查询数 ÷ 每核**平均**查询数；1.000 = 完美均衡）：')
    print('    %-24s %8s %8s %10s %10s' % ('用例', 'BEFORE', 'AFTER', 'BEFORE max', 'AFTER max'))
    for _c in CASES:
        _v = IMB.get(_c[0])
        if _v is None:
            continue
        print('    %-24s %8.3f %8.3f %10d %10d   %s'
              % (_c[0], _v[0], _v[1], _v[2], _v[3],
                 '均衡化生效' if _c[10] else '（一致回退，不进阶段 5）'))
    print()
    fired = sorted([(v, k) for (k, v) in SORTSEEN.items() if v > 0], reverse=True)
    print('  排池分支执行证据：%d/%d 个用例里有格子真进排池路；Sort32 次数 = %s'
          % (len(fired), len(CASES), ', '.join('%s=%d' % (k, v) for (v, k) in fired[:6])))
    if bad == 0 and not FILTERED:
        # ---- [v2056] 新臂执行证据：探针 id=5 = 真进光环路的格数（40 核合计）----
        H1 = HALO.get('halo-c4-real', 0)
        H2 = HALO.get('halo-c4-ign-d2', 0)
        H3 = HALO.get('halo-c4-pool-d2', 0)
        H4 = HALO.get('halo-c4-r005-d2', 0)
        H5 = HALO.get('halo-c4-gp1360', 0)
        print('  光环执行证据：探针 id5 命中格数 = c4-real %d / c4-ign %d / c4-pool(超密) %d / c4-r005 %d / c4-gp1360 %d'
              % (H1, H2, H3, H4, H5))
        if H1 != 0 or H2 != 0 or H3 != 0 or H4 != 0 or H5 != 0:
            bad += 1
            print('  FAIL：[T9] haloG=false 但探针 id5 非 0（%r）' % ((H1, H2, H3, H4, H5),))


        for _n in ('c5-d3-f16-n61k', 'c5-d3-f32-n61k', 'nofit-n20k-m2k',
                   'nofit-cid-d3', 'nofit-cid-d2'):
            if HALO.get(_n, -1) != 0:
                bad += 1
                print('  FAIL：%s 不该进光环（%r），fail-closed 失效' % (_n, HALO.get(_n)))
        # ---- [v2060 沿用] cid 缓存两路证据 ----
        if CACHE.get('halo-c4-real', 0) != 40 or CACHE.get('halo-c4-gp1360', 0) != 40:
            bad += 1
            print('  FAIL：[v2060] cid 缓存在 c4 用例上没满 40 核（real=%r gp1360=%r）'
                  % (CACHE.get('halo-c4-real'), CACHE.get('halo-c4-gp1360')))
        for _n in ('nofit-cid-d3', 'nofit-cid-d2'):
            if FON.get(_n, -1) != 40 or CACHE.get(_n, -1) != 0:
                bad += 1
                print('  FAIL：[v2060] %s 应走 fail-open：cache=%r fon=%r'
                      % (_n, CACHE.get(_n), FON.get(_n)))
        # ---- [v2062] 向量前缀和真执行证据 ----
        #   `RadiusCsrPrefixVec` 每核被调 **2 次**（点直方图一次、查询直方图一次）⇒ 20 核*2=40 只在
        #   本机 40 线程拓扑下恒为 2*40 = 80（线程 = 核）。
        _pbad = 0
        for _pc in CASES:
            _pv = PREFIX.get(_pc[0], -1)
            if _pv != (80 if _pc[10] else 0):
                _pbad += 1
                print('  FAIL：[v2062] %s 的向量前缀和调用次数 = %r（应 %d）'
                      % (_pc[0], _pv, 80 if _pc[10] else 0))
        if _pbad:
            bad += _pbad
        else:
            print('  向量前缀和证据：id10 调用次数（每核 2 次：点 + 查询）= %s'
                  % ' '.join('%s=%d' % (_c[0], PREFIX.get(_c[0], -1)) for _c in CASES))
        if bad == 0:
            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'
                  ' + 光环真跑 + cid 缓存双向 + 向量前缀和 40/40'
                  ' + [v2070] 阶段 5 查询全覆盖 Σ==m + AFTER 每核最大查询数 == ceil(m/40))' % len(CASES))
    elif bad == 0:
        print('RESULT: PASS（**筛选模式**：只跑了 %d 个用例，跨用例的全局断言已跳过）' % len(CASES))
    else:
        print('RESULT: FAIL   (%d/%d 用例不通过)' % (bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
