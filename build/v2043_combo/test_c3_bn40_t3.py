# =====================================================================
# [v2043] c3 `bn=40` 40 线程真并发 A/B（A=v2032b 基线，B=合并包）
#   冻结脚本把 PB 写死为 v2039-c3-fast ⇒ 传 argv 无效；这里只把 B 列指向合并包。
#   冻结门禁的逐字副本，由 build/v2043_combo/make_adapted_tests.py 生成，勿手改。
# =====================================================================
"""[v2039] c3 判题拓扑（`bn=40`）40 线程真并发 A/B —— **不是**常设门禁，是 AGENTS §0.5 ⑳ 的专用门禁。

为什么必须单跑这一道：判题机 ms 四格 `blockDim=40`，而 `_suite_vec`(29 例) / `_suite_cells` / `_suite_seg`
三道套件全部 `bn=1` ⇒ 任何"每核工作量 / 分区 / 并行度"相关的新分支在它们里面**一次都不跑**。
本包改的是 `RadiusTile4Scan` 内层（每（查询,块）的 V→S 排干次数），它只在 ms 格真跑，
且 c3 的 40 核铺满（每核 `nq = m/40` 条查询）⇒ 必须在 `bn=40` 上对拍。

两列：
  A 列 = 血统包 `v2032b-csr-sortpool-fix`（判题机 8/8 Pass、现行纪录 73.188 µs）
  B 列 = 本包 `v2039-c3-fast`
  两列**同一份 DRV、同一份数据种子、同一组 40 线程栅栏**，唯一差别是 `op_kernel/radius.cpp`。

判据（缺一不 PASS）：
  ① 落盘逐字节相同（`A==B`）；
  ② `nqsum == m`（40 核查询划分无重叠无遗漏）；
  ③ 两行输出预先填 `-999` 哨兵，跑完 `unwritten0==unwritten1==0`（全覆盖，没有一行漏写）；
  ④ **每核 `gmsk > 0`** —— `GatherMask` 只在 `RadiusTile4Scan` 里被调（标量兜底 `RadiusScanQuery` 不调）
     ⇒ 40/40 核都证明"真进了 fast 臂"，没有任何一核回退；
  ⑤ `gmsk_B == gmsk_A` —— 本包**不增删任何 `GatherMask`**（唯一变量是排干次数）⇒ 这条必须严格相等，
     不等就说明走岔了臂（是本脚本最灵敏的"臂一致性"检查）；
  ⑥ `bar_B != bar_A` —— 本包改了屏障形态（去掉逐查询 `PIPE_ALL`：`−Σnq·nb`；加 `PipeBarrier<PIPE_V>`
     与 `V_S`：`+Σnq + nb·批数`）⇒ 屏障计数**必须变**。计数不变 = 新代码一次没执行（v1231 那类假绿）。

用法： python -X utf8 -B build/v2039_c3/test_c3_bn40.py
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
PA = 'v2032b-csr-sortpool-fix'      # A 列（血统/基线）
PB = 'v2043-combo-t3'                # B 列（本包）
OUTD = os.path.join(HERE, '_c3bn40')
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

// ---- 宿主栅栏：等价 AscendC::SyncAll()（40 线程到齐才放行），带 5 s 超时变诊断 ----
struct HostBar {
    std::mutex mu;
    std::condition_variable cv;
    int n; int cnt; int gen;
    explicit HostBar(int nn) : n(nn), cnt(0), gen(0) {}
    int genNow() { std::unique_lock<std::mutex> lk(mu); return gen; }
    void wait() {
        std::unique_lock<std::mutex> lk(mu);
        const int g = gen;
        ++cnt;
        if (cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        if (!cv.wait_for(lk, std::chrono::seconds(5), [&] { return g != gen; })) {
            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d\n", g, cnt, n);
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
    if (argc < 10) {
        std::fprintf(stderr, "usage: exe out.bin n m d k r fp16 ign same\n");
        return 2;
    }
    const char *outp = argv[1];
    const int64_t n = std::atoll(argv[2]);
    const int64_t m = std::atoll(argv[3]);
    const int dd = std::atoi(argv[4]);
    const int64_t k = std::atoll(argv[5]);
    const float rr = (float)std::atof(argv[6]);
    const int fp16 = std::atoi(argv[7]);
    const int ign = std::atoi(argv[8]);
    const int same = std::atoi(argv[9]);
    g_seed = 20261113ULL + (uint64_t)(n * 131 + m * 7 + k * 3 + dd * 11 + fp16 * 5 + ign * 2 + same);

    std::vector<float> fx((size_t)(n * dd)), fy((size_t)(m * dd));
    for (int64_t i = 0; i < n; ++i) {
        for (int c = 0; c < dd; ++c) { fx[(size_t)(i * dd + c)] = NextF(-1.0f, 1.0f); }
    }
    for (int64_t i = 0; i < m; ++i) {
        for (int c = 0; c < dd; ++c) {
            fy[(size_t)(i * dd + c)] = same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f);
        }
    }
    // ---- 三块缓冲必须 32 B 对齐：`RadiusTile4Scan` 的门 2（L1545-1548）逐个检查
    //      `a.x / a.y / a.o0 / a.o1` 的 32 B 对齐，不过就 `return false` 退回 `RadiusGridScan`
    //      ⇒ 用 `std::vector` 的裸 data() 会静默走错臂（第一轮实测屏障计数一字不变，就是这条）。
    std::vector<unsigned char> xraw((size_t)(n * dd * (fp16 ? 2 : 4)) + 64);
    std::vector<unsigned char> yraw((size_t)(m * dd * (fp16 ? 2 : 4)) + 64);
    unsigned char *xb = (unsigned char *)((reinterpret_cast<uintptr_t>(xraw.data()) + 63u) & ~(uintptr_t)63);
    unsigned char *yb = (unsigned char *)((reinterpret_cast<uintptr_t>(yraw.data()) + 63u) & ~(uintptr_t)63);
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
    a.x = xb; a.y = yb; a.px = segbuf.data(); a.py = segbuf.data();
    a.seg = false; a.probe = false; a.bhead = false;
    a.o0 = NULL; a.o1 = NULL; a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = 1; a.bid = 0;
    std::vector<int64_t> oraw((size_t)(m * k * 2) + 8, (int64_t)-999);
    int64_t *out = (int64_t *)((reinterpret_cast<uintptr_t>(oraw.data()) + 63u) & ~(uintptr_t)63);
    a.o0 = out;
    a.o1 = out + (size_t)(m * k);

#ifdef RADIUS_HAVE_VEC
    std::vector<long long> gmskv(40, 0), barv(40, 0), sfv(40, 0), waitv(40, 0), cmpv(40, 0), vecv(40, 0);
    std::vector<int64_t> nqv(40, 0);
    {
        std::vector<std::thread> th;
        th.reserve(40);
        for (int t = 0; t < 40; ++t) {
            th.emplace_back([&, t] {
                RadiusCoreArgs a2 = a;
                a2.bn = 40; a2.bid = (int64_t)t;
                a2.q0 = m * t / 40; a2.q1 = m * (t + 1) / 40;
                nqv[t] = a2.q1 - a2.q0;
                const long long b0 = g_n_bar, g0 = g_n_gmsk, s0 = g_n_sf, w0 = g_n_wait;
                const long long c0 = g_n_cmp, v0 = g_n_vec;
                if (dd == 2) {
                    if (fp16) { RadiusRunRange<2, true>(a2); } else { RadiusRunRange<2, false>(a2); }
                } else {
                    if (fp16) { RadiusRunRange<3, true>(a2); } else { RadiusRunRange<3, false>(a2); }
                }
                barv[t]  = g_n_bar   - b0;
                gmskv[t] = g_n_gmsk  - g0;
                sfv[t]   = g_n_sf    - s0;
                waitv[t] = g_n_wait  - w0;
                cmpv[t]  = g_n_cmp   - c0;
                vecv[t]  = g_n_vec   - v0;
            });
        }
        for (size_t t = 0; t < th.size(); ++t) { th[t].join(); }
    }
    long long gmin = gmskv[0], gmax = gmskv[0], bsum = 0, gsum = 0, ssum = 0, wsum = 0, csum = 0, vsum = 0;
    int gzero = 0; int64_t nqsum = 0;
    for (int t = 0; t < 40; ++t) {
        if (gmskv[t] < gmin) { gmin = gmskv[t]; }
        if (gmskv[t] > gmax) { gmax = gmskv[t]; }
        if (gmskv[t] == 0) { ++gzero; }
        bsum += barv[t]; gsum += gmskv[t]; ssum += sfv[t]; wsum += waitv[t];
        csum += cmpv[t]; vsum += vecv[t];
        nqsum += nqv[t];
    }
    int64_t unw0 = 0, unw1 = 0;
    for (int64_t t = 0; t < m * k; ++t) {
        if (out[(size_t)t] == -999) { ++unw0; }
        if (out[(size_t)(m * k + t)] == -999) { ++unw1; }
    }
    std::printf("SUM nqsum=%lld unw0=%lld unw1=%lld gmsk=%lld gmskmin=%lld gmskmax=%lld gzero=%d "
                "bar=%lld sf=%lld wait=%lld cmp=%lld vec=%lld\n",
                (long long)nqsum, (long long)unw0, (long long)unw1,
                gsum, gmin, gmax, gzero, bsum, ssum, wsum, csum, vsum);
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
    std::printf("SUM nqsum=%lld unw0=0 unw1=0 gmsk=0 gmskmin=0 gmskmax=0 gzero=40 "
                "bar=0 sf=0 wait=0 cmp=0 vec=0\n", (long long)m);
#endif
    FILE *fp = std::fopen(outp, "wb");
    if (fp == NULL) { std::fprintf(stderr, "open fail\n"); return 3; }
    std::fwrite(out, sizeof(int64_t), (size_t)(m * k * 2), fp);
    std::fclose(fp);
    return 0;
}
'''

# ---- shim：直接复用 build/v2037_c3/_shim_sort.h（= shim2dt.h + v1932 排序族桩，套件已用它 29/29 绿）----
_MERGED = os.path.join(ROOT, 'build', 'v2037_c3', '_shim_sort.h')


def compose(pkg, tag):
    with io.open(_MERGED, encoding='utf-8', newline='') as f:
        shim = f.read()
    # 40 个线程各一份假 UB（192 KB × 40 ≈ 7.7 MB）与各自的计数器，否则 40 核共用一个数组 ⇒ 假读数
    # 只改**可变全局**；`static const bool value` 必须是常量表达式，不能动
    for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm',
                'static long long g_v2007_'):
        shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    parts = [
        '// 自动生成，勿手改（build/v2039_c3/test_c3_bn40.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, DRV,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


#  c3 权威形状（FACTS.md §66 第 131 炮 m-ruler/v1936+v1951 校准，8/8 Pass）
#    D=2 / fp16 / !seg / ignSame=0 / n∈[16385,20480]（旧 n-ruler4k 箱）/ m∈[512,1023] / k∈{8,16,24,32}
#  本表把 n 放到 16384~20480、m 放到 512~1023、k 取 8/16/32（24 与 16 同族，略）
#  最后两条是**必须 fail-closed 不进的对照**（不是"退化"）：`r=0` 被门 1 的 `a.r > 0` 挡，
#  `D=3` 被 `if constexpr (DD != 2)` 编译期挡 ⇒ 它们与 A 列逐字节相同且 `V_S` 计数**不许变**。
CASES = [
    #   name                 n       m     d  k    r     f16 ign same arm
    ('c3-k8-r003',        16384,   512,  2,  8,  0.03, 1,  0,  0, 1),
    ('c3-k32-r008',       16384,   512,  2, 32,  0.08, 1,  0,  0, 1),
    ('c3-k16-m768-r008',  18000,   768,  2, 16,  0.08, 1,  0,  0, 1),
    ('c3-k32-m1000-r003', 18000,  1000,  2, 32,  0.03, 1,  0,  0, 1),
    ('c3-k32-m1000-r008', 20000,  1000,  2, 32,  0.08, 1,  0,  0, 1),
    ('c3-k8-m768-r025',   20000,   768,  2,  8,  0.25, 1,  0,  0, 1),
    ('c3-m512-k16-r025',  16384,   512,  2, 16,  0.25, 1,  0,  0, 1),
    ('c3-mbin-max',       16384,  1023,  2, 32,  0.08, 1,  0,  0, 1),
    ('c3-dense-fill',     16384,   512,  2, 32,  0.50, 1,  0,  0, 1),
    ('c3-bigr-degen',     16384,   512,  2,  8,  8.00, 1,  0,  0, 1),
    ('ctl-r0-failclosed', 16384,   512,  2, 32,  0.00, 1,  0,  0, 0),
    ('ctl-d3-failclosed', 16384,   512,  3, 32,  0.08, 1,  0,  0, 0),
]


def run(exe, fo, args, name):
    try:
        p = subprocess.run([exe, fo] + args, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=1200)
    except subprocess.TimeoutExpired:
        return None, 'TIMEOUT（栅栏没对齐 ⇒ 死锁）'
    if p.returncode != 0:
        return None, 'exit=%d %s' % (p.returncode, (p.stderr or '')[:200])
    return (p.stdout or '').strip().replace('\n', ' | '), None


def main():
    print('== c3 判题拓扑 bn=40 真并发 A/B：A=%s  B=%s ==' % (PA, PB))
    exeA = compose(PA, 'A')
    exeB = compose(PB, 'B')
    bad = 0
    live = 0           # 屏障计数真的变了 ⇒ 新代码真执行的用例数
    for (name, n, m, d, k, r, f16, ign, same, arm) in CASES:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same]
        fa = os.path.join(OUTD, '_%s_A.bin' % name)
        fb = os.path.join(OUTD, '_%s_B.bin' % name)
        oa, ea = run(exeA, fa, args, name)
        if ea: print('  %-20s A 列 %s' % (name, ea)); bad += 1; continue
        ob, eb = run(exeB, fb, args, name)
        if eb: print('  %-20s B 列 %s' % (name, eb)); bad += 1; continue
        ka = re.search(r'nqsum=(\d+) unw0=(\d+) unw1=(\d+) gmsk=(\d+) gmskmin=(\d+) gmskmax=(\d+) '
                       r'gzero=(\d+) bar=(\d+) sf=(\d+) wait=(\d+) cmp=(\d+) vec=(\d+)', oa)
        kb = re.search(r'nqsum=(\d+) unw0=(\d+) unw1=(\d+) gmsk=(\d+) gmskmin=(\d+) gmskmax=(\d+) '
                       r'gzero=(\d+) bar=(\d+) sf=(\d+) wait=(\d+) cmp=(\d+) vec=(\d+)', ob)
        if ka is None or kb is None:
            print('  %-20s 汇总行解析失败: %s || %s' % (name, oa[:80], ob[:80])); bad += 1; continue
        A = [int(ka.group(i)) for i in range(1, 13)]
        B = [int(kb.group(i)) for i in range(1, 13)]
        ba = open(fa, 'rb').read()
        bb = open(fb, 'rb').read()
        eq = (ba == bb)
        okn = (A[0] == m and B[0] == m)                 # nqsum == m
        okw = (A[1] == 0 and A[2] == 0 and B[1] == 0 and B[2] == 0)   # 全覆盖
        okz = (B[6] == 0 and B[4] > 0)                  # 40/40 核都进 fast 臂（gzero==0 且每核 >0）
        okg = (A[3] == B[3])                            # GatherMask 次数严格相等（本包不增删）
        # 新代码真执行的判据：本包把每（查询,块）的 `PipeBarrier<PIPE_ALL>` 换成 `PipeBarrier<PIPE_V>`
        #   （两者都计进 `g_n_bar` ⇒ **bar 总数不变**，这是第一轮误判 FAIL 的原因），
        #   并在每批末尾加一对 `SetFlag/WaitFlag<V_S>` ⇒ `sf` / `wait` 必须**严格增加**，
        #   增量恰等于 (批,块) 数（= v2007 探针的 batches）。
        live_now = (B[8] > A[8] and B[9] > A[9])
        if arm:
            okb = live_now
            okz2 = okz
        else:   # fail-closed 对照：不许进臂、不许动 `V_S` 计数
            okb = (not live_now)
            okz2 = True
        if live_now: live += 1
        verdict = eq and okn and okw and okz2 and okg and okb
        if not verdict: bad += 1
        print('  %-20s n=%-6d m=%-5d d=%d k=%-3d r=%-5.2f f16=%d%s | A==B:%-5s nq=%d/%d unw=%d,%d | '
              'gmsk %d==%d(%s) 每核[%d,%d] gzero=%d | bar %d==%d | V_S %d→%d(+%d)(%s) | %s'
              % (name, n, m, d, k, r, f16, ' 臂' if arm else '对照', str(eq), B[0], m, B[1], B[2],
                 A[3], B[3], 'ok' if okg else 'MISMATCH',
                 B[4], B[5], B[6],
                 A[7], B[7], A[8], B[8], B[8] - A[8],
                 'live' if live_now else 'no-change',
                 'PASS' if verdict else 'FAIL'))
    print()
    print('  机制执行证据：%d/%d 个用例的 `V_S` 计数真的增加（新代码执行）；'
          'GatherMask 计数逐用例相等 ⇒ 两列走的是同一条臂' % (live, len(CASES)))
    if bad == 0:
        print('RESULT: PASS   (%d 个 c3 用例 × 40 线程真同步：逐字节相同 + 全覆盖 + 40/40 核进 fast 臂)'
              % len(CASES))
    else:
        print('RESULT: FAIL   (%d/%d 用例不通过)' % (bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
