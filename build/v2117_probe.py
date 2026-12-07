# -*- coding: utf-8 -*-
"""v2117 结构计数器探针：跑 v2116 基线的 RadiusGlobalCSR（40 线程真同步），
输出「每条查询 / 每个格」的**结构工作量**（DMA 次数、UB 标量读写、向量指令数与 lane 数、
GatherMask/Compare 次数与 lane 数、排序次数、屏障数、GM 标量读）+ 探针路径分布。

注意：本机没有 NPU ⇒ 这里**不是时间**，是"发了多少条指令 / 搬了多少 lane"的结构账。
价格律只用于把结构账换算成**量级**（UB 标量 7.4 cycle、GM 标量读 73 cycle、向量 1 lane/cycle/64 lane
为吞吐下界 + 1 条发射），全部标 [UNVERIFIED]。
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
SHIM = os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h')
OUTD = os.path.join(ROOT, 'build', 'v2117_probe_out')
os.makedirs(OUTD, exist_ok=True)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = _load(AB, 'ab2dt')

CHILD_SRC = io.open(os.path.join(ROOT, 'build', 'v2108_verify', '_run_v2108_child.py'),
                    encoding='utf-8').read()
# 只借它的三块桩文本（排序族 / 探针），不借它的 DRV
_S32 = io.open(os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h'),
               encoding='utf-8', newline='').read()
_i = _S32.index('// [v1932] 排序族桩')
_j = _S32.index('Cast 三族补充')
_CAST2 = '''// [v2032] 补一条 Cast(float<-int32)
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {
    ++g_n_vec; (void)rm;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}
'''
_sb = _CAST2 + _S32[_i:_j]
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
SORT_STUB = ('\n// ---- [v2032] 排序族桩 ----\n'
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
SORT_STUB = SORT_STUB.replace(_S1, _S2)
_M6 = '''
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
'''
_t = SORT_STUB.rstrip('\n')
SORT_STUB = _t[:-1] + _M6 + '}\n'
PROBE_STUB = '''
static thread_local long long g_pb[16] = {0};
static thread_local long long g_pb2[8] = {0};
static thread_local long long g_pbu[24] = {0};
static thread_local long long g_pbs[24] = {0};
static thread_local long long g_pba[24] = {0};
inline void RadiusProbeHook(int id, int v) {
    if (id < 0) { return; }
    if (id >= 16) { if (id < 24) { g_pb2[id - 16] += v; } return; }
    if (id == 11 || id == 14 || id == 15) { g_pb[id] += v; return; }
    ++g_pb[id];
    if (id == 3) { int q = (v < 0) ? 0 : (v > 23 ? 23 : v); ++g_pba[q]; return; }
    int bk = (v < 0) ? 0 : (v / 64);
    if (bk > 23) { bk = 23; }
    if (id == 1) { ++g_pbu[bk]; } else if (id == 2 || id == 5) { ++g_pbs[bk]; }
}
'''
SORT_STUB += PROBE_STUB

# ---- lane 计数器补丁：所有向量算子的 body 都以 ++g_n_vec; 开头，count 名统一 ----
LANE_OPS = ['Duplicate', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul']
DECL = 'static long long g_n_lane = 0;   // 向量 lane 总数（本探针新增）\n'


def patch_shim(shim):
    shim = shim.replace('static long long g_n_vec = 0;',
                        'static long long g_n_vec = 0;\n' + DECL, 1)
    for op in LANE_OPS:
        old = 'inline void %s(LocalTensor<T> dst' % op
        idx = shim.find(old)
        if idx < 0:
            raise SystemExit('lane 补丁锚点缺失: ' + op)
        seg_end = shim.find('{ ++g_n_vec;', idx)
        if seg_end < 0:
            raise SystemExit('lane 补丁体锚点缺失: ' + op)
        shim = shim[:seg_end] + '{ ++g_n_vec; g_n_lane += (long long)count;' + \
               shim[seg_end + len('{ ++g_n_vec;'):]
    shim = shim.replace('++g_n_vec; ++g_n_cmp;', '++g_n_vec; ++g_n_cmp; g_n_lane += (long long)calCount;', 1)
    shim = shim.replace('(void)srcMode; ++g_n_vec; ++g_n_gmsk;',
                        '(void)srcMode; ++g_n_vec; ++g_n_gmsk; g_n_lane += (long long)calCount;', 1)
    for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
        shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    return shim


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
#include <vector>

static std::atomic<int> g_stage[40];
static std::atomic<int> g_gen[40];
struct HostBar {
    std::mutex mu; std::condition_variable cv; int n; int cnt; int gen;
    explicit HostBar(int nn) : n(nn), cnt(0), gen(0) {}
    int genNow() { std::unique_lock<std::mutex> lk(mu); return gen; }
    void wait() {
        std::unique_lock<std::mutex> lk(mu);
        const int g = gen; ++cnt;
        if (cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        if (!cv.wait_for(lk, std::chrono::seconds(20), [&] { return g != gen; })) {
            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d stage=", g, cnt, n);
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_stage[i].load()); }
            std::fprintf(stderr, " retgen=");
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_gen[i].load()); }
            std::fprintf(stderr, "\n"); std::fflush(stderr); std::_Exit(8);
        }
    }
};
static HostBar g_bar(40);
struct HostSync40 { void operator()() const { g_bar.wait(); } };

static uint64_t g_seed = 20261113ULL;
static inline uint32_t NextU() { g_seed ^= g_seed << 13; g_seed ^= g_seed >> 7; g_seed ^= g_seed << 17; return (uint32_t)(g_seed >> 11); }
static inline float NextF(float lo, float hi) {
    const float u = (float)(int32_t)(NextU() & 16777215u) / 16777216.0f;
    return lo + (hi - lo) * u;
}

int main(int argc, char **argv) {
    if (argc < 8) { std::fprintf(stderr, "usage: exe n m d k r ign same\n"); return 2; }
    const int64_t n = std::atoll(argv[1]);
    const int64_t m = std::atoll(argv[2]);
    const int dd = std::atoi(argv[3]);
    const int64_t k = std::atoll(argv[4]);
    const float rr = (float)std::atof(argv[5]);
    const int ign = std::atoi(argv[6]);
    const int same = std::atoi(argv[7]);
    g_seed = 20261113ULL + (uint64_t)(n * 131 + m * 7 + k * 3 + dd * 11 + ign * 2 + same);
    std::vector<float> fx((size_t)(n * dd));
    for (int64_t i = 0; i < n; ++i) for (int c = 0; c < dd; ++c) fx[(size_t)(i * dd + c)] = NextF(-1.0f, 1.0f);
    std::vector<float> fy((size_t)(m * dd));
    for (int64_t i = 0; i < m; ++i) for (int c = 0; c < dd; ++c)
        fy[(size_t)(i * dd + c)] = same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f);
    std::vector<int> xs((size_t)(n * dd));
    for (size_t t = 0; t < (size_t)(n * dd); ++t) xs[t] = (int)(fx[t] * 1000.0f);
    std::vector<int64_t> segbuf(4, 0);
    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = 1; a.bx = 1; a.n = n; a.q0 = 0; a.q1 = m;
    a.r2 = rr * rr; a.r = rr; a.ignSame = (ign != 0);
    a.x = (uint8_t *)fx.data(); a.y = (uint8_t *)fy.data();
    a.px = segbuf.data(); a.py = segbuf.data();
    a.seg = false; a.probe = false; a.bhead = false;
    a.o0 = NULL; a.o1 = NULL; a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = 1; a.bid = 0;
    std::vector<int64_t> out((size_t)(m * k * 2 + 16), (int64_t)-999);
    int64_t *o0p = (int64_t *)((((uintptr_t)out.data()) + 63u) & ~(uintptr_t)63u);
    a.o0 = o0p; a.o1 = o0p + (size_t)(m * k);

    std::vector<int> okv(40, 0);
    std::vector<int64_t> nqv(40, 0);
    std::vector<long long> cnt(40 * 24, 0);
    std::vector<std::thread> ths;
    for (int t = 0; t < 40; ++t) {
        ths.emplace_back([&, t] {
            RadiusCoreArgs a2 = a;
            a2.bn = 40; a2.bid = (int64_t)t;
            a2.q0 = m * t / 40; a2.q1 = m * (t + 1) / 40;
            nqv[t] = a2.q1 - a2.q0;
            g_n_dc = 0; g_n_dcc = 0; g_n_get = 0; g_n_set = 0; g_n_get_gm = 0;
            g_n_vec = 0; g_n_lane = 0; g_n_gath = 0; g_n_cmp = 0; g_n_gmsk = 0;
            g_n_bar = 0; g_n_sf = 0; g_n_wait = 0;
            g_n_sort32 = 0; g_n_mrgsort = 0; g_viol = 0;
            bool ok = false;
            if (dd == 2) { ok = RadiusGlobalCSR<2, false>(a2, HostSync40{}); }
            else { ok = RadiusGlobalCSR<3, false>(a2, HostSync40{}); }
            okv[t] = ok ? 1 : 0;
            g_stage[t].store(ok ? 1 : 0);
            g_gen[t].store(g_bar.genNow());
            long long c[24] = {g_n_dc, g_n_dcc, g_n_get, g_n_set, g_n_get_gm, g_n_vec, g_n_lane,
                               g_n_gath, g_n_cmp, g_n_gmsk, g_n_bar, g_n_sf, g_n_wait,
                               g_n_sort32, g_n_mrgsort, g_viol, g_pb[2], g_pb[1], g_pb[3],
                               g_pb[6], g_pb[7], g_pb[5], g_pb[14], g_pb[15]};
            for (int i = 0; i < 24; ++i) cnt[t * 24 + i] = c[i];
            for (int i = 0; i < 24; ++i) {
                cnt[0 * 24 + i] = cnt[0 * 24 + i];
            }
        });
    }
    for (int t = 0; t < 40; ++t) { ths[t].join(); }
    int nok = 0; long long nqsum = 0;
    long long T[24] = {0};
    for (int t = 0; t < 40; ++t) {
        nok += okv[t]; nqsum += nqv[t];
        for (int i = 0; i < 24; ++i) T[i] += cnt[t * 24 + i];
    }
    const char *NM[24] = {"dc_elems", "dma_calls", "ub_get", "ub_set", "gm_get", "vec_calls", "vec_lanes",
                          "gather", "cmp", "gmask", "bars", "setflag", "waitflag",
                          "sort32", "mrgsort", "viol", "spok_cells", "nosok_cells", "batches",
                          "qsArm", "qsArmOK", "halo", "gs", "cp"};
    std::printf("RESULT ok=%d nqsum=%lld", nok, (long long)nqsum);
    for (int i = 0; i < 24; ++i) std::printf(" %s=%lld", NM[i], T[i]);
    std::printf("\n");
    return 0;
}
'''


def compose(kernel, tag):
    shim = patch_shim(io.open(SHIM, encoding='utf-8').read())
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// auto-generated by build/v2117_probe.py  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, SORT_STUB,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_PROBE 1',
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
        raise SystemExit('compile failed: ' + tag)
    return exe


CASES = [
    # name, n, m, d, k, r, ign, same
    ('c4-k64',        20480, 22272, 2, 64, 0.1260, 0, 0),
    ('c4-sparse-r01', 16384, 16384, 2, 64, 0.1000, 0, 0),
    ('c4-dense-r20',  20480,  8192, 2, 64, 2.0000, 0, 0),
    ('c4-same-ign',   16384, 16384, 2, 64, 0.1500, 1, 1),
    ('c4-k32',        16384,  8192, 2, 32, 0.1260, 0, 0),
    ('c4-m81920',     20480, 81920, 2, 64, 0.1500, 0, 0),
    ('c5-d3-k64',     61440,  5120, 3, 64, 0.1000, 0, 0),
]


def main():
    kernel = os.path.join(ROOT, 'ops', 'radius', 'v2116-t29-combo', 'op_kernel', 'radius.cpp')
    if len(sys.argv) > 1:
        kernel = sys.argv[1]
    cases = CASES
    if len(sys.argv) > 2:
        cases = [c for c in CASES if any(s in c[0] for s in sys.argv[2:])]
    exe = compose(kernel, 'v2117p')
    rows = []
    hdr = ('%-15s %7s %7s | %5s %5s %5s | %6s %6s %6s %6s | %6s %6s | %6s %6s %6s | %5s %5s'
           % ('case', 'nq/core', 'spok', 'dma', 'ubR', 'ubW', 'vecC', 'lane', 'gmR', 'sort', 'bars', 'gmsk',
              'spok', 'nosok', 'batch', 'halo', 'qsArm'))
    print(hdr)
    print('-' * len(hdr))
    for name, n, m, d, k, r, ign, same in cases:
        p = subprocess.run([exe, str(n), str(m), str(d), str(k), '%.4f' % r, str(ign), str(same)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            print(name, 'RUN FAIL', p.returncode, (p.stderr or '')[-400:])
            continue
        kv = dict(re.findall(r'(\w+)=(-?\d+)', p.stdout))
        q = int(kv['nqsum'])
        per = lambda s: (float(kv[s]) / max(1, q))
        print('%-15s %7.1f %7s | %5.1f %5.1f %5.1f | %6.1f %6.1f %6.1f %6.1f | %6.1f %6.1f | %6s %6s %6s | %5s %5s'
              % (name, q / 40.0, kv['spok_cells'], float(kv['dma_calls']) / max(1, q),
                 float(kv['ub_get']) / max(1, q), float(kv['ub_set']) / max(1, q),
                 float(kv['vec_calls']) / max(1, q), float(kv['vec_lanes']) / max(1, q),
                 float(kv['gm_get']) / max(1, q), float(kv['sort32']) / max(1, q),
                 float(kv['sort32']) / max(1, q) + 0, float(kv['gmask']) / max(1, q),
                 kv['spok_cells'], kv['nosok_cells'], kv['batches'], kv['halo'], kv['qsArm']))
        rows.append((name, kv))
    print()
    print('—— 每核总量（= 40 核之和 / 40，直接对 452 us / 40 核的账）——')
    print('%-15s %6s | %6s %6s %6s | %7s %9s %6s | %5s %5s' % (
        'case', 'nq', 'dma', 'ubR+W', 'gmR', 'vecC', 'lane', 'gmask', 'sort', 'bars'))
    for name, kv in rows:
        tot = lambda s: int(kv[s]) / 40.0
        print('%-15s %6.0f | %6.0f %6.0f %6.0f | %7.0f %9.0f %6.0f | %5.0f %5.0f' % (
            name, tot('nqsum'), tot('dma_calls'), tot('ub_get') + tot('ub_set'), tot('gm_get'),
            tot('vec_calls'), tot('vec_lanes'), tot('gmask'), tot('sort32'), tot('bars')))
    print()
    print('比例：lane 数 / DMA 次数 / 排序次数 / 屏障次数 —— 谁是被摊到每条查询上的主项，看这里。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
