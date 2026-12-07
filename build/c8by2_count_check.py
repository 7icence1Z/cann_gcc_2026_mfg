# -*- coding: utf-8 -*-
"""v2351-c8by2 的"c8 双喂"定位仪器（新建脚本，不是常设门禁）。

血统：本文件从 `build/qvs4_count_check.py`（我 2026-12-03 为 v2350-qvs4 建的机制计数器）派生，
只改驱动部分：每个场景按 **bn=20 与 bn=40 两种判题拓扑**各跑一遍，并**逐核**打印
`GatherMask` 次数（`gmsk` 是"查询被喂进 RadiusSmallDirect 多少次"的代理），最后打印
`Σ 每核 gmsk`，用来回答两件事：

  ① `by>1` 是否让同一批查询被喂两遍（对照实验：只把 `by` 从 2 改成 1，其余不动）；
  ② `Σnq == m` 还是 `Σnq == 2m`（后者就是双喂铁证）。

计数口径（shim2dt.h 冻结区，不能改）：
  gmsk = `GatherMask` 调用数（真机上它带 `rsvdCnt` 出参 => 每次一次 V->S 往返）
  get  = 标量 `GetValue`（UB 标量读，V->S 之后才能读）
  sf / wait = 全部 SetFlag / WaitFlag
  vec  = 向量指令调用数（不含 Gather/GatherMask）

用法: python -X utf8 -B build/c8by2_count_check.py v2335-us4-fma
      python -X utf8 -B build/c8by2_count_check.py v2351-c8by2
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
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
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

# ---- 调用探针：seam 在 tail（全局入口的薄路径），接缝调用在 core（RadiusRunRange）----
_c1 = 'bool hit = false;'
_c2 = '                    if (hit) {\n#ifdef RADIUS_PROBE'
_c3 = 'if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
assert tail.count(_c1) == 1, 'c1'
assert tail.count(_c2) == 1, 'c2'
assert core.count(_c3) == 1, 'c3'
_probe1 = ('bool hit = false;\n'
           '                    printf("CALL seam bid=%lld bn=%lld q0=%lld q1=%lld fm=%lld nq=%lld by=%lld\\n",\n'
           '                           (long long)bid, (long long)bn, (long long)q0, (long long)q1,\n'
           '                           (long long)fm, (long long)nq, (long long)tvBy);')
_probe2 = ('                    { printf("CALLR seam bid=%lld hit=%d\\n", (long long)bid, (int)hit); }\n'
           '                    if (hit) {\n#ifdef RADIUS_PROBE')
_probe3 = ('{ const bool _rr = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'
           ' printf("CALL rr bid=%lld qs0=%lld qs1=%lld nq=%lld r=%d\\n",'
           ' (long long)GetBlockIdx(), (long long)qs0, (long long)qs1,'
           ' (long long)(qs1 - qs0), (int)_rr);'
           ' if (_rr) { return; } }')
tail = tail.replace(_c1, _probe1).replace(_c2, _probe2)
core = core.replace(_c3, _probe3)
PROBE_HOOKS = '// (call probes injected into core/tail text)\n'
assert 'CALL seam' in tail and 'CALL rr' in core, 'inject'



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
// ================= 驱动：直接调 `radius()` 全局入口，逐核计数 =================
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

struct Scn { const char *nm; uint32_t n, m, d, k, bx, by, fp16, ign; float r; int bn; };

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
    printf("SCN %s bn=%d m=%u\n", s.nm, bn, s.m);
    const long long v0 = AscendC::g_n_vec, b0 = AscendC::g_n_bar, f0 = AscendC::g_n_sf;
    const long long w0 = AscendC::g_n_wait, t0 = AscendC::g_n_get;
    const long long c0 = AscendC::g_n_cmp, g0 = AscendC::g_n_gmsk, m0 = AscendC::g_n_get_gm;
    uint64_t h = 1469598103934665603ULL;
    for (int i = 0; i < bn; ++i) {
        const long long gi = AscendC::g_n_gmsk, ti = AscendC::g_n_get, vi = AscendC::g_n_vec;
        g_k_bid = i;
        launch<DT, SM, false>(a[i]);
        printf("PC %d %lld %lld %lld\n", i,
               AscendC::g_n_gmsk - gi, AscendC::g_n_get - ti, AscendC::g_n_vec - vi);
        const unsigned char *p = (const unsigned char *)a[i].out;
        for (size_t j = 0; j < sizeof(a[i].out); ++j) { h ^= (uint64_t)p[j]; h *= 1099511628211ULL; }
    }
    kv("vec", AscendC::g_n_vec - v0);   kv("bar", AscendC::g_n_bar - b0);
    kv("sf", AscendC::g_n_sf - f0);     kv("wait", AscendC::g_n_wait - w0);
    kv("get", AscendC::g_n_get - t0);   kv("cmp", AscendC::g_n_cmp - c0);
    kv("gmsk", AscendC::g_n_gmsk - g0); kv("getgm", AscendC::g_n_get_gm - m0);
    kvh("outsum", h);
}

template <typename DT, bool SM>
static void all(const Scn *ss, int ns) {
    for (int i = 0; i < ns; ++i) {
        static EntryBufs a[40];
        run<DT, SM>(a, ss[i].bn, ss[i]);
    }
}

int main() {
    g_k_bn = 1; g_k_bid = 0;
    static const Scn f32s[] = {
        {"c1like",  237u, 75u, 3u, 32u, 1u, 1u, 0u, 0u, 2.0f, 20},
        {"c1like",  237u, 75u, 3u, 32u, 1u, 1u, 0u, 0u, 2.0f, 40},
        {"c2like",  114u, 42u, 2u, 32u, 2u, 2u, 0u, 0u, 2.0f, 20},
        {"c2like",  114u, 42u, 2u, 32u, 2u, 2u, 0u, 0u, 2.0f, 40},
    };
    static const Scn f16s[] = {
        {"c7like",  465u, 77u, 3u, 32u, 1u, 1u, 1u, 0u, 2.0f, 20},
        {"c7like",  465u, 77u, 3u, 32u, 1u, 1u, 1u, 0u, 2.0f, 40},
        {"c8by2",   114u, 43u, 2u, 32u, 1u, 2u, 1u, 0u, 2.0f, 20},
        {"c8by2",   114u, 43u, 2u, 32u, 1u, 2u, 1u, 0u, 2.0f, 40},
        {"c8by1",   114u, 43u, 2u, 32u, 1u, 1u, 1u, 0u, 2.0f, 20},
        {"c8by1",   114u, 43u, 2u, 32u, 1u, 1u, 1u, 0u, 2.0f, 40},
    };
    static const Scn ms[] = {
        {"mslike", 2048u, 96u, 2u, 32u, 1u, 1u, 0u, 0u, 2.0f, 40},
    };
    all<float, true>(f32s, 4);
    all<half, true>(f16s, 6);
    all<float, false>(ms, 1);
    return 0;
}
'''


def build():
    outd = os.path.join(tempfile.gettempdir(), '_c8by2_count')
    os.makedirs(outd, exist_ok=True)
    tu = os.path.join(outd, '_tu_%s.cpp' % PKG)
    text = '\n'.join([
        '// 自动生成（build/c8by2_count_check.py）  pkg=%s' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        shim, shim_sort,
        'using namespace AscendC;',
        PROBE_HOOKS,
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
    return out


def main():
    out = build()
    for _ln in out.splitlines():
        if _ln.startswith('CALL'):
            print(_ln)
    scns = []          # 保序：每项 {'nm','bn','m','kv':{...},'pc':[(gmsk,get,vec),...]}
    cur = None
    for ln in out.splitlines():
        m = re.match(r'SCN (\S+) bn=(\d+) m=(\d+)', ln)
        if m:
            cur = {'nm': m.group(1), 'bn': int(m.group(2)), 'm': int(m.group(3)), 'kv': {}, 'pc': []}
            scns.append(cur)
            continue
        m = re.match(r'KV (\S+) (\S+)', ln)
        if m and cur is not None:
            cur['kv'][m.group(1)] = m.group(2)
            continue
        m = re.match(r'PC (\d+) (\d+) (\d+) (\d+)', ln)
        if m and cur is not None:
            cur['pc'].append((int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))))
    if not scns:
        print(out)
        raise SystemExit('没有场景输出（编译过但没跑？）')

    print('%-8s %3s %3s %6s %6s %8s %6s %6s %10s %s' % (
        'scn', 'bn', 'm', 'gmsk', 'Σgmsk', 'Σ/m', 'get', 'vec', 'sf/wait', 'outsum'))
    for s in scns:
        g = int(s['kv'].get('gmsk', -1))
        sg = sum(p[1] for p in s['pc'])
        print('%-8s %3d %3d %6d %6d %8.2f %6s %6s %10s %s' % (
            s['nm'], s['bn'], s['m'], g, sg, sg / float(s['m']) if s['m'] else 0.0,
            s['kv'].get('get', '?'), s['kv'].get('vec', '?'),
            s['kv'].get('sf', '?') + '/' + s['kv'].get('wait', '?'), s['kv'].get('outsum', '?')))

    print('\n-- 逐核 gmsk（只列 >0 的核；括号里是 get/vec）--')
    for s in scns:
        if s['nm'] not in ('c8by2', 'c8by1'):
            continue
        nz = [(i, g, t, v) for (i, g, t, v) in s['pc'] if g > 0]
        print('%-8s bn=%2d  核数>0 = %2d  Σgmsk = %3d  分布 = %s%s' % (
            s['nm'], s['bn'], len(nz), sum(p[1] for p in nz),
            ' '.join('%d:%d(%d/%d)' % (i, g, t, v) for (i, g, t, v) in nz[:12]),
            ' ...' if len(nz) > 12 else ''))

    print('\n-- 判据行 --')
    for s in scns:
        sg = sum(p[1] for p in s['pc'])
        print('SUMCHECK %-8s bn=%2d m=%3d Σgmsk=%3d  %s' % (
            s['nm'], s['bn'], s['m'], sg,
            ('== m' if sg == s['m'] else ('== 2m  <== 双喂' if sg == 2 * s['m'] else '≠ m ≠ 2m'))))
    print('RESULT: RAN OK')
    return 0


sys.exit(main())
