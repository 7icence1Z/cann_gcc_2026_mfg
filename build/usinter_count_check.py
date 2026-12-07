# -*- coding: utf-8 -*-
"""v2353-usinter（多查询交错发射）的机制计数 —— 新建脚本，**不是常设门禁**。

用途（AGENTS §9⑳ 的补丁）：`run_suite.py` / `v2325_us_tu.py` 两道门只对拍输出，
对「每核工作量 / 核数」相关的新分支零覆盖。本脚本直接调 `radius()` 全局入口（真机路径），
按 `B ∈ {1, 20, 8}` 逐核跑，读 shim 计数器 + 逐核 `nq`。

计数口径（`build/research/2dtile/shim2dt.h`，冻结区不能改）：
  vec  = 向量指令调用数（口径不含 Gather/GatherMask）
  bar  = `PipeBarrier` 次数
  cmp  = `CompareScalar` 次数
  gmsk = `GatherMask` 次数
  get  = 标量 `GetValue`（UB）次数

逐核 `nq` 的来源（不插桩，用计数器的物理含义反解）：
  薄路径 `RadiusSmallDirect` 每查询恰好 1 次 `GatherMask`（压实，L2692）；
  `D == 2` 的**进入块**另有 2 次 `GatherMask`（解交错，L2526/L2529，每块固定 2 条）。
  ⇒ `nq_meas(i) = gmsk(i)`                        （D == 3）
     `nq_meas(i) = gmsk(i) - 2·[gmsk(i) > 0]`     （D == 2）
  `nq_exp(i) = floor(m·(i+1)/B) - floor(m·i/B)`（kernel 入口 L5813-5814 的分片式）。

用法: python -X utf8 -B build/usinter_count_check.py <包名> [B ...]
预期: 对 v2335-us4-fma（S=1 基线）与 v2353-usinter（S=4 交错）各跑一次；
      c1like / c7like / c8like 的 `Σnq_meas == m`，c2like 的 `Σnq_meas == 0`（**预期不进薄路径**）。
"""
import io
import os
import re
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, 'research', '2dtile'))
import ab2dt as ab  # noqa: E402

SIM = ab.SIM
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2353-usinter'
BNS = [int(x) for x in sys.argv[2:]] or [1, 20, 8]
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
TILING = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
assert os.path.isfile(KERNEL), KERNEL

BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

src = io.open(KERNEL, encoding='utf-8', newline='').read()
assert BEGIN in src and END in src
core = src.split(BEGIN, 1)[1].split(END, 1)[0]
tail = src.split(END, 1)[1].replace('}  // namespace', '', 1)
til = io.open(TILING, encoding='utf-8', newline='').read().replace('#pragma once', '')
shim = io.open(ab.SHIM, encoding='utf-8').read()
_OLD = 'static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));'
assert shim.count(_OLD) == 1
shim = shim.replace(_OLD, 'static thread_local unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));')
shim_sort = io.open(os.path.join(HERE, 'v2202_suite', 'shim_sort.h'), encoding='utf-8').read()

STUBS = r'''
#define __global__
#define GM_ADDR uint8_t*
#define KERNEL_TASK_TYPE_DEFAULT(x) ((void)0)
#define KERNEL_TYPE_MIX_AIV_1_0 0
#define REGISTER_TILING_DEFAULT(x) ((void)0)
#define MTE2_S MTE2_V
namespace AscendC { inline void SyncAll() {} }
static long long g_k_bn = 1;
static long long g_k_bid = 0;
inline int64_t GetBlockNum() { return g_k_bn; }
inline int64_t GetBlockIdx() { return g_k_bid; }
'''

MAIN = r'''
// ================= 驱动：直接调 `radius()` 全局入口 =================
struct EntryBufs {
    alignas(64) float x[8192];
    alignas(64) float y[8192];
    alignas(64) int64_t px[8];
    alignas(64) int64_t py[8];
    alignas(64) int64_t out[2 * 64 * 96];
    alignas(64) uint32_t tl[12];
};

static void fill(EntryBufs &b, uint32_t n, uint32_t m, uint32_t d, uint32_t k,
                 uint32_t bx, uint32_t by, uint32_t fp16, uint32_t ign, float r) {
    for (uint32_t i = 0; i < 8192u; ++i) { b.x[i] = 0.0f; b.y[i] = 0.0f; }
    for (uint32_t i = 0; i < n * d; ++i) b.x[i] = (float)((int32_t)(i * 37 % 97)) * 0.13f;
    for (uint32_t i = 0; i < m * d; ++i) b.y[i] = (float)((int32_t)(i * 53 % 89)) * 0.11f + 0.5f;
    for (uint32_t i = 0; i < 8u; ++i) { b.px[i] = 0; b.py[i] = 0; }
    for (uint32_t i = 0; i <= bx; ++i) b.px[i] = (int64_t)((uint64_t)n * i / bx);
    for (uint32_t i = 0; i <= by; ++i) b.py[i] = (int64_t)((uint64_t)m * i / by);
    for (uint32_t i = 0; i < 2u * 64u * 96u; ++i) b.out[i] = -12345;
    b.tl[0] = n; b.tl[1] = m; b.tl[2] = d; b.tl[3] = k; b.tl[4] = bx; b.tl[5] = by;
    b.tl[6] = fp16; b.tl[7] = ign;
    union { float f; uint32_t u; } c; c.f = r * r; b.tl[8] = c.u;
    c.f = r; b.tl[9] = c.u;
    b.tl[10] = 0u;   // spin
    b.tl[11] = 0u;   // qblk
}

static uint64_t fnv(const void *p, size_t nb) {
    const unsigned char *s = (const unsigned char *)p;
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < nb; ++i) { h ^= (uint64_t)s[i]; h *= 1099511628211ULL; }
    return h;
}
static void kv(const char *name, long long v) { printf("KV %s %lld\n", name, v); }
static void kvh(const char *name, uint64_t v) { printf("KV %s %016llx\n", name, (unsigned long long)v); }

struct Scn { const char *nm; uint32_t n, m, d, k, bx, by, fp16, ign; float r; };

template <typename DT, bool SM, bool CSR>
static void launch(EntryBufs &b) {
    radius<DT, SM, CSR>(reinterpret_cast<GM_ADDR>(b.x), reinterpret_cast<GM_ADDR>(b.y),
                        reinterpret_cast<GM_ADDR>(b.px), reinterpret_cast<GM_ADDR>(b.py),
                        reinterpret_cast<GM_ADDR>(b.out), nullptr,
                        reinterpret_cast<GM_ADDR>(b.tl));
}

template <typename DT, bool SM>
static void run(EntryBufs *a, int bn, const Scn &s) {
    for (int i = 0; i < bn; ++i) a[i] = EntryBufs();
    for (int i = 0; i < bn; ++i) fill(a[i], s.n, s.m, s.d, s.k, s.bx, s.by, s.fp16, s.ign, s.r);
    g_k_bn = bn;
    printf("SCN %s bn=%d m=%u d=%u\n", s.nm, bn, s.m, s.d);
    uint64_t h = 1469598103934665603ULL;
    for (int i = 0; i < bn; ++i) {
        g_k_bid = i;
        const long long v0 = AscendC::g_n_vec, b0 = AscendC::g_n_bar, c0 = AscendC::g_n_cmp;
        const long long g0 = AscendC::g_n_gmsk, t0 = AscendC::g_n_get, f0 = AscendC::g_n_sf;
        launch<DT, SM, false>(a[i]);
        printf("CORE %d %lld %lld %lld %lld %lld %lld\n", i,
               AscendC::g_n_gmsk - g0, AscendC::g_n_vec - v0, AscendC::g_n_bar - b0,
               AscendC::g_n_cmp - c0, AscendC::g_n_get - t0, AscendC::g_n_sf - f0);
        const unsigned char *p = (const unsigned char *)a[i].out;
        for (size_t j = 0; j < sizeof(a[i].out); ++j) { h ^= (uint64_t)p[j]; h *= 1099511628211ULL; }
    }
    kvh("outsum", h);
}

template <typename DT, bool SM>
static void all(const Scn *ss, int ns, int bn) {
    for (int i = 0; i < ns; ++i) {
        static EntryBufs a[40];
        run<DT, SM>(a, bn, ss[i]);
    }
}

int main() {
    g_k_bn = 1; g_k_bid = 0;
    static const Scn f32s[] = {
        {"c1like", 237u, 75u, 3u, 8u, 1u, 1u, 0u, 0u, 2.0f},
        {"c2like", 114u, 42u, 2u, 8u, 2u, 2u, 0u, 0u, 2.0f},
    };
    static const Scn f16s[] = {
        {"c7like", 465u, 77u, 3u, 8u, 1u, 1u, 1u, 0u, 2.0f},
        {"c8like", 114u, 43u, 2u, 8u, 1u, 2u, 1u, 0u, 2.0f},
    };
    const int bns[] = { BN_LIST };
    for (size_t k = 0; k < sizeof(bns) / sizeof(bns[0]); ++k) {
        all<float, true>(f32s, 2, bns[k]);
        all<half,  true>(f16s, 2, bns[k]);
    }
    return 0;
}
'''


def build():
    outd = os.path.join(tempfile.gettempdir(), '_usinter_count')
    os.makedirs(outd, exist_ok=True)
    tu = os.path.join(outd, '_tu_%s.cpp' % PKG)
    main = MAIN.replace('BN_LIST', ', '.join(str(b) for b in BNS))
    text = '\n'.join([
        '// 自动生成（build/usinter_count_check.py）  pkg=%s  bn=%s' % (PKG, BNS),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        shim, shim_sort,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        til, STUBS, core, tail, main,
    ])
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    exe = os.path.join(outd, '_%s.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O1', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（入口段没能过编译器）')
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = r.stdout or ''
    print(out)
    return out


def main():
    out = build()
    bad = 0
    scns = []
    cur = None
    for ln in out.splitlines():
        m = re.match(r'SCN (\S+) bn=(\d+) m=(\d+) d=(\d+)', ln)
        if m:
            cur = {'nm': m.group(1), 'bn': int(m.group(2)), 'm': int(m.group(3)),
                   'd': int(m.group(4)), 'cores': []}
            scns.append(cur)
            continue
        m = re.match(r'CORE (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)', ln)
        if m and cur is not None:
            cur['cores'].append({'i': int(m.group(1)), 'gmsk': int(m.group(2)),
                                 'vec': int(m.group(3)), 'bar': int(m.group(4)),
                                 'cmp': int(m.group(5)), 'get': int(m.group(6)),
                                 'sf': int(m.group(7))})
    print('')
    print('%-8s %3s %5s %6s %6s %5s %6s %6s %6s %6s %7s' % (
        'scn', 'B', 'm', 'nq_src', 'sum_nq', 'ok', 'vec', 'bar', 'cmp', 'gmsk', 'get'))
    order = [('c1like', 3, 75), ('c2like', 2, 42), ('c7like', 3, 77), ('c8like', 2, 43)]
    for nm, dd, mm in order:
        for sc in scns:
            if sc['nm'] != nm:
                continue
            B = sc['bn']
            tot = {'vec': 0, 'bar': 0, 'cmp': 0, 'gmsk': 0, 'get': 0}
            nq_meas = 0
            nq_exp = 0
            ok = 0
            dist = {}
            for c in sc['cores']:
                for k in tot:
                    tot[k] += c[k]
                i = c['i']
                e = (sc['m'] * (i + 1)) // B - (sc['m'] * i) // B
                nq_exp += e
                meas = c['gmsk'] - (2 if (dd == 2 and c['gmsk'] > 0) else 0)
                nq_meas += meas
                dist[meas] = dist.get(meas, 0) + 1
                if meas == e and e > 0:
                    ok += 1
            exp_sum = (sc['m'] if nm != 'c2like' else 0)
            tag = 'PASS'
            if nq_meas != exp_sum:
                # bn=1 ⇒ nq = m > 16 ⇒ 薄路径被 L2340-2341 的 `nq > 16` 整块拒绝（预期行为，
                # 不是分块错）。判据只在判题机拓扑 B ∈ {8,20} 上生效。
                if B == 1:
                    tag = 'INFO(薄路径拒绝:nq>16)'
                else:
                    tag = 'FAIL'
                    bad += 1
            print('%-8s %3d %5d %6d %6d %2d/%-2d %6d %6d %6d %6d %7d   %s%s  nq={%s}' % (
                nm, B, sc['m'], nq_exp, nq_meas, ok, B, tot['vec'], tot['bar'],
                tot['cmp'], tot['gmsk'], tot['get'], tag,
                '' if exp_sum == sc['m'] else '（c2 不进薄路径⇒Σnq=0 为预期）',
                ','.join('%d×%d' % (k, v) for k, v in sorted(dist.items()))))
    print('')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


sys.exit(main())
