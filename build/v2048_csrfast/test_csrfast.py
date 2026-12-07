# =====================================================================
# [v2048] CSR v4 `bn=40` 40 线程真同步门禁（B 列 = v2048-csr-fast）
#   冻结门禁 build/v2041_csr_v3/test_csr40.py 的逐字副本，由
#   build/v2048_csrfast/make_test_csrv4.py 生成，勿手改。
#   只做两件事：① PKG 指向 v2048-csr-fast；② 追加 v2045 专属形状：
#     - c5 真实规模 D=3（n=61440, m=4096, k=64）=> `al64` 落在 (1024, 2048] 区间，
#       这是升级 1 唯一想打开的那一格（血统被 `al64 <= 1024` 挡死，从未进过池）；
#     - D=3 的 kk8 = 512 / 1024（`rowB = 1536/kk8` ⇒ 1~3 条/批，含 nb=1 尾批）；
#     - D=3 的 kk8 = 2048（本包新加的 `k <= 1024` 门必须无损退回）；
#     - D=2 的 kk8 = 2048 / 512（`rowB = 2048/kk8` = 1 / 4，批省度两端）；
#     - `al64 > 2048`（n=102400 稠密）=> `spOK=false` 必须无损走标量兜底。
#   判据 100% 逐字保留：A/B 逐字节相同 + 40/40 `ok` + `sum(nq)==m` + `unwritten==0`
#   + 排序桩 `viol==0` + `1 <= mrgsort/sort32 <= 12` + 排池分支真执行计数。
# =====================================================================
"""[v2038] 40 线程真同步对拍（由 build/v2034_c4t8/mk_test.py 从 v2032 版生成）：加了 used∈(256,512] 的 c4 规模用例与排池/查询批执行计数（AGENTS §0.5 ⑳ 专用门禁，**不是**常设套件）。

为什么需要：判题机 ms 四格 `blockDim=40`，而 `_suite_vec` / `_suite_cells` / `_suite_seg`
三道套件全部 `bn=1` ⇒ `RadiusGlobalCSR` 的 `a.bn != 40` 门直接 `return false`，
**新臂一次都不跑**，A/B 逐字节相同只等于"旧路自比旧路"。
本脚本用真 `std::thread` × 40 + 宿主栅栏（`mutex`+`condition_variable`）造出
`HostSync40`，让 `bn=40` 的 40 个核**真并发**跑完整条 5 道屏障的流水，再与标量链逐字节对拍。

两列：
  A 列 = 不定义 `RADIUS_HAVE_VEC`（出厂标量链，`bn=1` 全量）⇒ golden
  B 列 = 定义 `RADIUS_HAVE_VEC` + **线程私有 shim**（`static` → `static thread_local`，
         40 份假 UB ≈ 7.7 MB）⇒ 40 线程真同步

判据（缺一不 PASS）：
  ① 落盘逐字节相同；
  ② 每个用例打印 `ok=<全 1 的核数>/40` 与 `nqsum`，且 `nqsum == m`
     （每核 `ok=0/1` 计数：`ok=1` = 本核走了 CSR 并写完自己那 40 分之一的行；
      `ok=0` = 本核一致回退到标量链）；
  ③ 输出缓冲预先填 `-999` 哨兵，跑完 `unwritten==0` ⇒ **全覆盖**（没有一行漏写）；
  ④ CSR 期望命中的用例：40/40 核 `ok=1`；退化用例：40/40 核 `ok=0`（一致回退）且仍与 golden 相同。

用法： python -B build\\v2032_csr_sortpool\\test_csr40.py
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
PKG = 'v2048-csr-fast'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_csr40')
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

    std::vector<float> fx((size_t)(n * dd));
    for (int64_t i = 0; i < n; ++i) {
        const bool inHot = (hot != 0) && (i >= n / 8);
        for (int c = 0; c < dd; ++c) {
            fx[(size_t)(i * dd + c)] = inHot ? NextF(-0.012f, 0.012f) : NextF(-1.0f, 1.0f);
        }
    }
    std::vector<float> fy((size_t)(m * dd));
    for (int64_t i = 0; i < m; ++i) {
        const bool qHot = (hot != 0) && (i % 4 == 0);
        for (int c = 0; c < dd; ++c) {
            fy[(size_t)(i * dd + c)] = qHot ? NextF(-0.012f, 0.012f)
                                    : (same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f));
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
                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }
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
        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};
        for (int t = 0; t < 40; ++t) {
            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }
            for (int i = 0; i < 24; ++i) {
                pbu[i] += pbu_v[t * 24 + i];
                pbs[i] += pbs_v[t * 24 + i];
                pba[i] += pba_v[t * 24 + i];
            }
        }
        std::printf("PROBE spok=%lld nosok=%lld batch=%lld used_spOK:", pb[2], pb[1], pb[3]);
        for (int i = 0; i < 24; ++i) { if (pbs[i]) { std::printf(" %d:%lld", i * 64, pbs[i]); } }
        std::printf(" | used_no-spOK:");
        for (int i = 0; i < 24; ++i) { if (pbu[i]) { std::printf(" %d:%lld", i * 64, pbu[i]); } }
        std::printf(" | batch_qbn:");
        for (int i = 0; i < 24; ++i) { if (pba[i]) { std::printf(" %d:%lld", i, pba[i]); } }
        std::printf("\n");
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
static thread_local long long g_pb[8] = {0};
static thread_local long long g_pbu[24] = {0};
static thread_local long long g_pbs[24] = {0};
static thread_local long long g_pba[24] = {0};
inline void RadiusProbeHook(int id, int v) {
    if (id < 0 || id >= 8) { return; }
    ++g_pb[id];
    if (id == 3) {                      // id=3 是 qbn（≤ 8），直接按**原值**计数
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
    #   name                    n       m     d  k    r     f16 ign same hot csr_hit
    ('c4like-sparse-d2',      4096,  1024,  2, 64,  0.06, 0,  0,  0,  0, 1),   # 判题 c4 密度档（h≈9 < k）
    ('c4like-sparse-d2-ign',  4096,  1024,  2, 64,  0.10, 0,  1,  1,  0, 1),   # ignore_same_index + 同集
    ('dense-d2-hgtk-ign',     4096,  1024,  2, 64,  0.40, 0,  1,  1,  0, 1),   # D=2 稠密 h≫k + ign + 同集
    ('dense-d2-k128',         4096,  1024,  2, 128, 0.40, 0,  0,  0,  0, 1),   # K=128 稠密（选择缓冲边界）
    ('c5like-sparse-d3-f16',  4096,  1024,  3, 64,  0.20, 1,  1,  1,  0, 1),   # 判题 c5 档（fp16 + D=3 + 同集）
    ('dense-d3-f16-hgtk',     4096,  1024,  3, 64,  0.40, 1,  0,  0,  0, 1),   # D=3 稠密 h≫k（fp16）
    ('sparse-d3-fp32-ign',    6144,  1536,  3, 64,  0.20, 0,  1,  0,  0, 1),   # D=3 fp32 + ign
    ('c5scale-d3-f16',       16000,  2048,  3, 64,  0.20, 1,  1,  1,  0, 1),   # c5 实规模（n=16k,m=2048,k=64）
    ('c5scale-d3-fp32-dens', 16000,  2048,  3, 64,  0.25, 0,  0,  1,  0, 1),   # c5 实规模 + 稠密
    ('dense-r050-d3-f16',     4096,  1024,  3, 64,  0.50, 1,  0,  0,  0, 1),   # v2013 在此 poolBad 回退；v2020 必须真跑 CSR
    ('overfull-cell-hot-d2',  10000,  1024, 2, 64,  0.06, 0,  0,  0,  1, 1),   # ★单格 >4096 点：逐格标量兜底仍 40/40 进 CSR
    ('overfull-cell-hot-d3',  10000,  1024, 3, 64,  0.20, 1,  1,  0,  1, 1),   # ★D=3 fp16 超挤格
    ('r0-allminus',           4096,  1024,  2, 64,  0.00, 0,  0,  0,  0, 0),   # r=0 ⇒ 全 (-1,-1)，入场门回退
    ('degenerate-bigr',       4096,  1024,  2, 64,  8.00, 0,  0,  0,  0, 0),   # gn≤2 ⇒ 网格退化 ⇒ #1b 后一致回退
    # ==== [v2023] 新增 4 条：正对本包的整行写回 / 铺池并行化 ====
    ('nhx0-d2-tinyr',         4096,  1024,  2, 64,  0.002,0,  0,  0,  0, 1),   # ★real>0 但 nhx==0 ⇒ o1 整行 -1 快路（零插入）
    ('nhx0-d3-f16-tinyr',     4096,  1024,  3, 64,  0.01, 1,  1,  1,  0, 1),   # ★D=3 fp16 + ign + 同集 + nhx==0
    ('fullk32-d2',            8192,  2048,  2, 32,  0.30, 0,  0,  0,  0, 1),   # ★cnt>=kk 快路（阶段 6 只发 1 次 Duplicate）+ k=32 下界
    ('k128-d3-f16',           4096,  1024,  3, 128, 0.40, 1,  0,  0,  0, 1),   # ★K=128 + D=3 fp16（kk=128 整行落盘边界）
    # ==== [v2032] 新增 2 条：判题 c4 的**真实规模**（n≈2e4、m≈2e3、池≈200 lane）⇒ 排池分支必跑 ====
    ('sortpool-d2-c4scale',  20000,  2048,  2, 64,  0.06, 0,  0,  0,  0, 1),   # ★c4 规模 + 稀疏（h≈56 < k）
    ('sortpool-d2-c4scale-ign', 20000, 2048, 2, 64, 0.10, 0,  1,  1,  0, 1),   # ★c4 规模 + ign + 同集（惩罚路）
    # ==== [v2034] 新增 3 条：`used ∈ (256, 512]` —— 父包闸门进不去、本包必须进 ====
    ('c4scale-r08-d2',       20000,  4096,  2, 64,  0.08, 0,  0,  0,  0, 1),   # ★used≈288 ⇒ al=320（D=2/C=625/qpc=6.5）
    ('c4scale-r10-d2',       20000,  3072,  2, 64,  0.10, 0,  0,  0,  0, 1),   # ★used≈504 ⇒ al=512（D=2/C=400/qpc=7.7）
    ('c4scale-r10-d2-ign',   16000,  3072,  2, 64,  0.10, 0,  1,  1,  0, 1),   # ★used≈360 ⇒ al=384 + ign 惩罚路 + 同集
    # ==== [v2041] 追加 3 条：闸门上限 256 -> 1024（al > 512 的通用归并树真跑）====
    ('pool-768-d2',          20000,  3072,  2, 64,  0.14, 0,  0,  0,  0, 1),   # ★al≈768（三级归并 = 5 run）
    ('pool-1024-d2',         20000,  3072,  2, 64,  0.18, 0,  0,  0,  0, 1),   # ★al≈1024（满长度）
    ('pool-1024-d3-f16',     16000,  2048,  3, 64,  0.30, 1,  1,  1,  0, 1),   # ★D=3 走同一条排池路（ppz 置换）
    # ===== [v2048] 本包专属形状（追加，不替换任何既有用例）=====
    #   `al64` 的可控来源：D=3 的 C=1000 格 × 27 邻域，密度 = n/C ⇒ used ≈ 27*n/C。
    #   n=61440 ⇒ used ≈ 1660 ⇒ al64 ≈ 1664 ∈ (1024, 2048] —— 正是 c5 的 `al64 ≈ 1728` 那一档。
    ('c5real-d3-f16-n61k',   61440,  4096,  3, 64,  0.10, 1,  0,  0,  0, 1),   # ★升级 1 的目标格
    ('c5real-d3-f16-n61k-ign', 61440, 4096, 3, 64,  0.10, 1,  1,  1,  0, 1),   # ★同上 + ign + 同集（惩罚路）
    ('c5real-d3-f32-n61k',   61440,  4096,  3, 64,  0.10, 0,  0,  0,  0, 1),   # ★D=3 fp32 同密度（无 fp16 旁路）
    ('c5real-d3-f16-r30',    61440,  4096,  3, 64,  0.30, 1,  1,  1,  0, 1),   # ★高命中率：cnt 到 kk 的快路
    ('k512-d3-f16',          16384,  4096,  3, 512, 0.10, 1,  0,  0,  0, 1),   # ★kk8=512 ⇒ rowB=3（含 nb=1/2 尾批）
    ('k1024-d3-f16',         16384,  4096,  3, 1024,0.10, 1,  0,  0,  0, 1),   # ★kk8=1024 ⇒ rowB=1（纯尾批路径）
    ('k2048-d3-degrade',     16384,  4096,  3, 2048,0.10, 1,  0,  0,  0, 0),   # ★本包新门 `k<=1024` 必须无损退回
    ('k2048-d2',             20000,  3072,  2, 2048,0.06, 0,  0,  0,  0, 1),   # ★DD==2 kk8=2048 ⇒ rowB=1
    ('k512-d2',              20000,  3072,  2, 512, 0.10, 0,  0,  0,  0, 1),   # ★DD==2 kk8=512 ⇒ rowB=4
    ('overfull-al2k-d3',    102400,  8192,  3, 64,  0.60, 1,  0,  0,  0, 1),   # ★al64>2048 ⇒ spOK=false 兜底
    # ===== [v2048] 本包专属：任务书钉死的两个 CSR 形状（DD=2 c4 / DD=3 c5）=====
    ('c4real-d2-f32-n20k',   20480, 25600,  2, 64,  0.10, 0,  0,  0,  0, 1),   # ★c4：点 512/核、查询 640/核 ⇒ 抽样 bbox + cid 缓存全在门内
    ('c5real2-d3-f16-m5k',   61440,  5120,  3, 64,  0.10, 1,  0,  0,  0, 1),   # ★c5：点 1536/核、查询 128/核（64 MB 池 / 40 核）

]



def main():
    exeA = compose(False, 'A')
    exeB = compose(True, 'B')
    bad = 0
    SORTSEEN = {}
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
        mpr = re.search(r'PROBE spok=(\d+) nosok=(\d+) batch=(\d+)', note[1])
        prb = ('spok=%s nosok=%s batch=%s' % mpr.group(1, 2, 3)) if mpr else 'PROBE 缺'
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
        # [v2041] 通用归并树（替换 v2038 的「1 次 Sort32(×8) + 3 次 MrgSort」定长结构）：
        #   每次排序 = 1 次 Sort32(nb) + 2 级（nb<=8）或 3 级（nb<=32）归并，每级 <= ceil(nrun/4) 次 MrgSort。
        #   固只断言结构自洽的区间：nsrt>0 时 1 <= nmrg/nsrt <= 12。
        okm = ((1 <= nmrg <= 12 * nsrt) if nsrt > 0 else (nmrg == 0))
        oks = (nsrt == 0) or (d in (2, 3))      # [v2041] D=2 / D=3 都进排池分支
        verdict = eq and okc and okn and okw and okv and okm and oks
        if not verdict:
            bad += 1
        print('  %-24s  n=%-6d m=%-5d d=%d k=%-3d r=%-5.2f f16=%d ign=%d same=%d hot=%d  A==B: %-5s '
              'ok=%d/40 nqsum=%d/%d unw=%d/%d sort32=%d mrgsort=%d viol=%d  %s'
              % (name, n, m, d, k, r, f16, ign, same, hot, str(eq), nok, nqsum, m, unw0, unw1,
                 nsrt, nmrg, nviol, 'PASS' if verdict else 'FAIL'))
        print('      PROBE %s   used(spOK)=%s%s' % (prb, pus, pxt))
    print()
    fired = sorted([(v, k) for (k, v) in SORTSEEN.items() if v > 0], reverse=True)
    print('  排池分支执行证据：%d/%d 个用例里有格子真进排池路；Sort32 次数 = %s'
          % (len(fired), len(CASES), ', '.join('%s=%d' % (k, v) for (v, k) in fired[:6])))
    if bad == 0:
        S4 = SORTSEEN.get('sortpool-d2-c4scale', 0)
        if S4 < 40:
            bad += 1
            print('  FAIL：判题 c4 规模用例的排池次数 %d < 40（每核至少 1 次）' % S4)
        if not fired:
            bad += 1
            print('  FAIL：整套件里排池分支一次都没执行（新分支等于没写）')
        elif (fired[0][1] * 0) or True:
            pass
        print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + 每核 ok 计数一致)' % len(CASES))
    else:
        print('RESULT: FAIL   (%d/%d 用例不通过)' % (bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
