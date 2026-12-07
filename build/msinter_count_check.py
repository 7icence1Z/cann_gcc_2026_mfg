# -*- coding: utf-8 -*-
"""v2352-msinter 的交错发射计数门（新建脚本，不是常设门禁）。

目的：`build/v2202_suite/run_suite.py` 与 `build/v2325_us_tu.py` 两道门只对拍输出，
**不报"臂内到底执行了多少条向量 op / 多少道 PipeBarrier / 每核多少条查询"**
（AGENTS §9⑳：门禁全跑 bn=1，对每核工作量/并行度相关的新分支零覆盖）。本脚本补这块：
直接调 `radius()` 全局入口（真机路径），按判题机拓扑逐核跑（ms 四格 bn=40，另跑 bn=1 对照），
读 shim2dt.h 的计数器，并在 CORE 段注入**逐臂入口 + 逐核 nq** 计数。

计数口径（shim2dt.h，冻结区不能改）：
  vec  = 向量指令调用数（口径不含 Gather/GatherMask）
  bar  = `PipeBarrier` 调用数（本包唯一机制变量的判据）
  cmp  = `CompareScalar` 调用数
  gmsk = `GatherMask` 调用数（每次带 rsvdCnt 出参 => 一次 V->S 往返）
  get  = 标量 `GetValue`
  臂入口 g_arm[i]（0 Tile4 / 1 UbDirect / 2 GridScan / 3 QueryCells / 4 GlobalCSR / 5 SmallDirect）
  每核 nq（g_nq[i] 的逐核增量）=> Σnq 必须 == m

用法: python -X utf8 -B build/msinter_count_check.py <包名>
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
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2352-msinter'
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


def inj(text, pat, add, flags=re.S, n=1):
    """在唯一匹配的 group(1) 之后插入 `add`。"""
    if flags is None:      # 位置参数误传 None => 视作「任意多处」
        flags = re.S
        n = None
    ms = list(re.finditer(pat, text, flags))
    if n is None:
        assert len(ms) > 0, 'anchor %r matched 0' % (pat,)
    else:
        assert len(ms) == n, 'anchor %r matched %d (want %d)' % (pat, len(ms), n)
    out = text
    for m in reversed(ms):
        p = m.end(1) if m.groups() else m.end()
        out = out[:p] + add + out[p:]
    return out


# ===== 插桩：逐臂入口 + 逐臂 nq + 热段执行次数 =====
core = inj(core, r'(bool RadiusTile4Scan\(.*?\)\s*\{)', ' ++g_arm[0]; g_nq[0] += qs1 - qs0;')
core = inj(core, r'(bool RadiusUbDirect\(.*?\)\s*\{)', ' ++g_arm[1];')
core = inj(core, r'(bool RadiusGridScan\(.*?\)\s*\{)', ' ++g_arm[2]; g_nq[2] += qs1 - qs0;')
core = inj(core, r'(bool RadiusSmallDirect\(.*?\)\s*\{)', ' ++g_arm[5]; g_nq[5] += qs1 - qs0;')
# UbDirect：真实查询区间（在 seam 早退之后）
core = inj(core, r'(const int64_t nq = q1 - q0;)', ' g_nq[1] += nq;')
# UbDirect 热段：T1(8) / T1(4) / T2(4) / T3(2) / 逐条兜底
core = inj(core, r'(for \(; qb \+ 8 <= gn; qb \+= 8\) \{)', ' ++g_hot[0];')
core = inj(core, r'(for \(; qb \+ 4 <= gn; qb \+= 4\) \{)', ' ++g_hot[1];')
core = inj(core, r'(for \(int32_t b0 = 0; b0 < nbad; b0 \+= 4\) \{)', ' ++g_hot[2];')
core = inj(core, r'(for \(int32_t b0 = 0; b0 < nstill; b0 \+= 2\) \{)', ' ++g_hot[3];')
core = inj(core, r'(for \(int32_t lb = 0; lb < nlow; \+\+lb\) \{)', ' ++g_hot[4];')
# 512-lane 单查询链（4 处：tec/慢路各两档）—— 交错后执行次数不变，bar 会降
core = inj(core, r'(Adds\(d2, c0\[uof\], -yy0, 512u\);)', ' ++g_hot[5];', None)
# GridScan 逐查询块 + 逐查询链
core = inj(core, r'(for \(int64_t q = 0; q < nq; \+\+q\) \{)', ' ++g_hot[6];', None)
core = inj(core, r'(Adds\(d2, c0, -yy0, al\);)', ' ++g_hot[7];', None)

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
static long long g_arm[8] = {0,0,0,0,0,0,0,0};
static long long g_nq[8]  = {0,0,0,0,0,0,0,0};
static long long g_hot[8] = {0,0,0,0,0,0,0,0};
'''

MAIN = r'''
// ================= 驱动：直接调 `radius()` 全局入口 =================
static float *g_x = 0;   // 点集（fp32 视图；fp16 用例按位写）
static float *g_y = 0;
static int64_t *g_out = 0;
static int64_t *g_px = 0;
static int64_t *g_py = 0;
static uint32_t *g_tl = 0;
static size_t g_outn = 0;

struct Lcg { uint32_t s; float next() { s = s * 1664525u + 1013904223u; return (float)((s >> 8) & 0xFFFFu) / 65536.0f; } };

static uint16_t f2h(float v) {
    uint32_t u; __builtin_memcpy(&u, &v, 4);
    uint32_t s = (u >> 16) & 0x8000u;
    int32_t  e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    uint32_t m = (u >> 13) & 0x3FFu;
    if (e <= 0)  { return (uint16_t)s; }
    if (e >= 31) { return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | m);
}

static void fill(uint32_t n, uint32_t m, uint32_t d, uint32_t bx, uint32_t by,
                 uint32_t fp16, float r) {
    Lcg a; a.s = 12345u;
    Lcg b; b.s = 99991u;
    for (uint32_t i = 0; i < n * d; ++i) g_x[i] = 0.001f + 0.998f * a.next();
    for (uint32_t i = 0; i < m * d; ++i) g_y[i] = 0.001f + 0.998f * b.next();
    if (fp16) {
        uint16_t *xh = (uint16_t *)g_x, *yh = (uint16_t *)g_y;
        for (uint32_t i = 0; i < n * d; ++i) xh[i] = f2h(g_x[i]);
        for (uint32_t i = 0; i < m * d; ++i) yh[i] = f2h(g_y[i]);
    }
    for (uint32_t i = 0; i < 8u; ++i) { g_px[i] = 0; g_py[i] = 0; }
    for (uint32_t i = 0; i <= bx; ++i) g_px[i] = (int64_t)((uint64_t)n * i / bx);
    for (uint32_t i = 0; i <= by; ++i) g_py[i] = (int64_t)((uint64_t)m * i / by);
    for (size_t i = 0; i < g_outn; ++i) g_out[i] = -12345;
    union { float f; uint32_t u; } c;
    g_tl[0] = n; g_tl[1] = m; g_tl[2] = d; g_tl[3] = fp16 ? 64u : 64u;
    g_tl[4] = bx; g_tl[5] = by; g_tl[6] = fp16; g_tl[7] = 0u;
    c.f = r * r; g_tl[8] = c.u;
    c.f = r;     g_tl[9] = c.u;
    g_tl[10] = 0u; g_tl[11] = 0u;
}

static uint64_t fnv(const void *p, size_t nb) {
    const unsigned char *s = (const unsigned char *)p;
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < nb; ++i) { h ^= (uint64_t)s[i]; h *= 1099511628211ULL; }
    return h;
}

struct Scn { const char *nm; uint32_t n, m, d, k, bx, by, fp16; float r; int bn; };

template <typename DT, bool SM, bool CSR>
static void launch() {
    radius<DT, SM, CSR>(reinterpret_cast<GM_ADDR>(g_x), reinterpret_cast<GM_ADDR>(g_y),
                        reinterpret_cast<GM_ADDR>(g_px), reinterpret_cast<GM_ADDR>(g_py),
                        reinterpret_cast<GM_ADDR>(g_out), nullptr,
                        reinterpret_cast<GM_ADDR>(g_tl));
}

template <typename DT, bool SM, bool CSR>
static void run(const Scn &s) {
    const int bn = s.bn;
    g_x   = new float[(size_t)s.n * s.d + 8192u * s.d];
    g_y   = new float[(size_t)s.m * s.d + 8192u * s.d];
    g_outn = (size_t)s.m * ((size_t)s.k + 8u) * 2u;   // kpad = ceil8(k) <= k+8
    g_out = new int64_t[g_outn];
    g_px = new int64_t[8]; g_py = new int64_t[8];
    g_tl = new uint32_t[12];
    for (size_t i = 0; i < (size_t)s.n * s.d + 8192u * s.d; ++i) g_x[i] = 0.0f;
    for (size_t i = 0; i < (size_t)s.m * s.d + 8192u * s.d; ++i) g_y[i] = 0.0f;
    fill(s.n, s.m, s.d, s.bx, s.by, s.fp16, s.r);
    g_tl[3] = s.k;
    g_k_bn = bn;
    const long long v0 = AscendC::g_n_vec, b0 = AscendC::g_n_bar, f0 = AscendC::g_n_sf;
    const long long w0 = AscendC::g_n_wait, t0 = AscendC::g_n_get;
    const long long c0 = AscendC::g_n_cmp, g0 = AscendC::g_n_gmsk, m0 = AscendC::g_n_get_gm;
    long long ar0[8], nq0[8], ho0[8];
    for (int i = 0; i < 8; ++i) { ar0[i] = g_arm[i]; nq0[i] = g_nq[i]; ho0[i] = g_hot[i]; }
    printf("SCN %s bn=%d n=%u m=%u d=%u k=%u fp16=%u\n", s.nm, bn, s.n, s.m, s.d, s.k, s.fp16);
    char bits[256]; bits[0] = 0;
    long long nqsum = 0, nqmin = 1 << 30, nqmax = 0;
    int armseen[8] = {0,0,0,0,0,0,0,0};
    for (int i = 0; i < bn; ++i) {
        g_k_bid = i;
        launch<DT, SM, CSR>();
        int aid = -1; long long aq = 0;
        for (int a = 0; a < 8; ++a) {
            long long dq = g_nq[a] - nq0[a];
            if (dq > 0) { if (aid < 0) { aid = a; aq = dq; } else { aq = -1; } }
        }
        if (i < 48) { char tmp[8]; snprintf(tmp, 8, "%d,", aid); strcat(bits, tmp); }
        if (aid >= 0 && aid < 8) armseen[aid] += 1;
        if (aq > 0) { nqsum += aq; if (aq < nqmin) nqmin = aq; if (aq > nqmax) nqmax = aq; }
    }
    printf("KV arm0_tile4 %lld\n", g_arm[0] - ar0[0]);
    printf("KV arm1_ubdir %lld\n", g_arm[1] - ar0[1]);
    printf("KV arm2_grid %lld\n",  g_arm[2] - ar0[2]);
    printf("KV arm3_cells %lld\n", g_arm[3] - ar0[3]);
    printf("KV arm4_csr %lld\n",   g_arm[4] - ar0[4]);
    printf("KV arm5_small %lld\n", g_arm[5] - ar0[5]);
    for (int a = 0; a < 6; ++a) if (armseen[a]) printf("KV percore_arm%d %d\n", a, armseen[a]);
    printf("KV nq_sum %lld\n", nqsum);
    printf("KV nq_min %lld\n", nqsum ? nqmin : 0);
    printf("KV nq_max %lld\n", nqmax);
    printf("KV percore_armbits %s\n", bits);
    for (int i = 0; i < 6; ++i) if (g_hot[i] != ho0[i]) printf("KV hot%d %lld\n", i, g_hot[i] - ho0[i]);
    printf("KV vec %lld\n",  AscendC::g_n_vec - v0);
    printf("KV bar %lld\n",  AscendC::g_n_bar - b0);
    printf("KV sf %lld\n",   AscendC::g_n_sf - f0);
    printf("KV wait %lld\n", AscendC::g_n_wait - w0);
    printf("KV get %lld\n",  AscendC::g_n_get - t0);
    printf("KV cmp %lld\n",  AscendC::g_n_cmp - c0);
    printf("KV gmsk %lld\n", AscendC::g_n_gmsk - g0);
    printf("KV getgm %lld\n", AscendC::g_n_get_gm - m0);
    printf("KV outsum %016llx\n", (unsigned long long)fnv(g_out, g_outn * 8u));
    delete[] g_x; delete[] g_y; delete[] g_out; delete[] g_px; delete[] g_py; delete[] g_tl;
    g_x = 0; g_y = 0; g_out = 0;
}

int main() {
    setvbuf(stdout, 0, _IONBF, 0);
    g_k_bn = 1; g_k_bid = 0;
    // 判题机 ms 四格形状（AGENTS §0.3 普查：c3 fp16 D2 K>=64 / c4 fp32 D2 K>=64 /
    //   c5 fp16 D3 K>=64 / c6 fp32 D2 K<64 且 k%8!=0）
    static const Scn f32[] = {
        {"c4like", 20180u, 7585u, 2u, 64u, 1u, 1u, 0u, 0.055f, 40},
        {"c6like", 1746u, 15232u, 2u, 20u, 1u, 1u, 0u, 0.135f, 40},
        {"c6bn1",  1746u, 15232u, 2u, 20u, 1u, 1u, 0u, 0.135f, 1},
    };
    static const Scn f16[] = {
        {"c3like", 17900u, 346u, 2u, 64u, 1u, 1u, 1u, 0.038f, 40},
        {"c5like", 62330u, 1515u, 3u, 64u, 1u, 1u, 1u, 0.022f, 40},
        {"c3bn1",  17900u, 346u, 2u, 64u, 1u, 1u, 1u, 0.038f, 1},
    };
    run<float, false, false>(f32[1]);   // c6
    run<half,  false, false>(f16[0]);   // c3
    run<float, false, true >(f32[0]);   // c4 = USE_CSR=1 那一支
    run<half,  false, true >(f16[1]);   // c5 = USE_CSR=1 那一支
    run<float, false, false>(f32[2]);   // c6 bn=1 对照
    run<half,  false, false>(f16[2]);   // c3 bn=1 对照
    return 0;
}
'''


def build():
    outd = os.path.join(tempfile.gettempdir(), '_msinter_count')
    os.makedirs(outd, exist_ok=True)
    tu = os.path.join(outd, '_tu_%s.cpp' % PKG)
    text = '\n'.join([
        '// 自动生成（build/msinter_count_check.py）  pkg=%s' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        shim, shim_sort,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        til, STUBS, core, tail, MAIN,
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
    if r.returncode != 0:
        sys.stderr.write('运行失败 rc=%d\n%s\n' % (r.returncode, (r.stderr or '')[-3000:]))
    return out


KEYS = ['arm1_ubdir', 'arm2_grid', 'arm4_csr', 'arm3_cells', 'arm0_tile4', 'arm5_small',
        'percore_arm1', 'percore_arm2', 'percore_arm4', 'nq_sum', 'nq_max',
        'hot0', 'hot2', 'hot3', 'hot4', 'hot5', 'hot6', 'hot7',
        'vec', 'bar', 'cmp', 'gmsk', 'get', 'outsum']


def main():
    out = build()
    print(out)
    scns = {}
    cur = None
    order = []
    for ln in out.splitlines():
        m = re.match(r'SCN (\S+) bn=(\d+) n=(\d+) m=(\d+)', ln)
        if m:
            cur = m.group(1)
            scns[cur] = {'bn': m.group(2), 'm': int(m.group(4))}
            order.append(cur)
            continue
        m = re.match(r'KV (\S+) (\S+)', ln)
        if m and cur:
            scns[cur][m.group(1)] = m.group(2)
    print()
    print('%-8s %3s %5s %8s %7s %6s %6s %5s %5s %6s %6s %6s %5s %5s %5s' % (
        'scn', 'bn', 'arm', 'nq_sum', '==m', 'vec', 'bar', 'cmp', 'gmsk', 'get',
        'hot0', 'hot2', 'hot4', 'hot5', 'hot6'))
    bad = 0
    for k in order:
        v = scns[k]
        arm = '-'
        for a, nm in ((1, 'ubdir'), (2, 'grid'), (4, 'csr'), (3, 'cells'), (0, 'tile4'), (5, 'small')):
            if int(v.get('arm%d_%s' % (a, nm.split('_')[0]), '0') or 0) > 0:
                arm = nm
                break
        m = v['m']
        nqs = int(v.get('nq_sum', '0') or 0)
        ok = 'YES' if nqs == m else ('BN1' if v['bn'] == '1' else '**NO**')
        if v['bn'] == '40' and arm in ('ubdir', 'grid', 'csr', 'cells') and nqs != m:
            bad += 1
        print('%-8s %3s %5s %8s %7s %6s %6s %5s %5s %6s %6s %6s %5s %5s %5s' % (
            k, v['bn'], arm, nqs, ok, v.get('vec', '?'), v.get('bar', '?'), v.get('cmp', '?'),
            v.get('gmsk', '?'), v.get('get', '?'), v.get('hot0', '0'), v.get('hot2', '0'),
            v.get('hot4', '0'), v.get('hot5', '0'), v.get('hot6', '0')))
    print()
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


sys.exit(main())
