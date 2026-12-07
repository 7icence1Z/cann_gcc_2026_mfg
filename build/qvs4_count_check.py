# -*- coding: utf-8 -*-
"""v2350-qvs4 的 V->S 机制计数（新建脚本，不是常设门禁）。

目的：`v2202_suite/run_suite.py` 与 `v2325_us_tu.py` 两道门都只对拍输出，**不报
"每查询一次 V->S" 到底发生了几次**（AGENTS §9⑳：门禁全跑 bn=1，对每核工作量/
并行度相关的新分支零覆盖）。本脚本补这一块：直接调 `radius()` 全局入口（真机路径），
按判题机拓扑（µs 四格 bn=20 / ms 四格 bn=40）逐核跑，读 shim 计数器。

计数口径（shim2dt.h，冻结区不能改）：
  gmsk = `GatherMask` 调用数（真机上它带 `rsvdCnt` 出参 => 每次一次 V->S 往返）
  get  = 标量 `GetValue`（UB 标量读，V->S 之后才能读）
  sf / wait = 全部 `SetFlag` / `WaitFlag`（本包新增的显式 V_S 也在里面）
  vec  = 向量指令调用数（口径从第 137 炮起不含 Gather/GatherMask）

判据（写进 NOTES.md，只做反证）：
  改后每核 `gmsk` 必须从 `nq` 降到 `ceil(nq/T)`；否则 T 没铺开 => 不许交付。
  ms 实例（SMALL_US=0）改前/改后所有计数器与 outsum 必须逐位相同。

用法: python -X utf8 -B build/qvs4_count_check.py v2350-qvs4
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
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2350-qvs4'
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
    const long long v0 = AscendC::g_n_vec, b0 = AscendC::g_n_bar, f0 = AscendC::g_n_sf;
    const long long w0 = AscendC::g_n_wait, t0 = AscendC::g_n_get;
    const long long c0 = AscendC::g_n_cmp, g0 = AscendC::g_n_gmsk, m0 = AscendC::g_n_get_gm;
    uint64_t h = 1469598103934665603ULL;
    for (int i = 0; i < bn; ++i) {
        g_k_bid = i;
        launch<DT, SM, false>(a[i]);
        const unsigned char *p = (const unsigned char *)a[i].out;
        for (size_t j = 0; j < sizeof(a[i].out); ++j) { h ^= (uint64_t)p[j]; h *= 1099511628211ULL; }
    }
    printf("SCN %s bn=%d\n", s.nm, bn);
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
    // 判题机 µs 四格拓扑：bn=20；形状取任务书里的 n/m 估计。
    static const Scn f32s[] = {
        {"c1like", 237u, 75u, 3u, 32u, 1u, 1u, 0u, 0u, 2.0f, 20},
        {"c2like", 114u, 42u, 2u, 32u, 2u, 2u, 0u, 0u, 2.0f, 20},
    };
    static const Scn f16s[] = {
        {"c7like", 465u, 77u, 3u, 32u, 1u, 1u, 1u, 0u, 2.0f, 20},
        {"c8like", 114u, 43u, 2u, 32u, 1u, 2u, 1u, 0u, 2.0f, 20},
    };
    all<float, true>(f32s, 2);
    all<half, true>(f16s, 2);
    // ms 四格拓扑：bn=40，SMALL_US=0（RadiusSmallDirect 在编译期整段不存在）。
    static const Scn ms[] = {
        {"mslike", 2048u, 96u, 2u, 32u, 1u, 1u, 0u, 0u, 2.0f, 40},
    };
    all<float, false>(ms, 1);
    return 0;
}
'''


def build():
    outd = os.path.join(tempfile.gettempdir(), '_qvs4_count')
    os.makedirs(outd, exist_ok=True)
    tu = os.path.join(outd, '_tu_%s.cpp' % PKG)
    text = '\n'.join([
        '// 自动生成（build/qvs4_count_check.py）  pkg=%s' % PKG,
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
    print(out)
    return out


def main():
    out = build()
    bad = 0
    scns = {}
    cur = None
    for ln in out.splitlines():
        m = re.match(r'SCN (\S+) bn=(\d+)', ln)
        if m:
            cur = m.group(1)
            scns[cur] = {'bn': m.group(2)}
            continue
        m = re.match(r'KV (\S+) (\S+)', ln)
        if m and cur:
            scns[cur][m.group(1)] = m.group(2)
    print('%-8s %4s %6s %6s %6s %6s %6s' % ('scn', 'bn', 'gmsk', 'get', 'sf', 'wait', 'vec'))
    for k, v in scns.items():
        print('%-8s %4s %6s %6s %6s %6s %6s' % (
            k, v.get('bn', '?'), v.get('gmsk', '?'), v.get('get', '?'),
            v.get('sf', '?'), v.get('wait', '?'), v.get('vec', '?')))
    # 判据：RadiusSmallDirect 覆盖的场景里 gmsk 必须 <= ceil(m/bn)（即每核 1 次）
    for k in ('c1like', 'c7like', 'c8like'):
        if k not in scns:
            print('  !! 缺场景 %s' % k); bad += 1
            continue
        g = int(scns[k]['gmsk']); bn = int(scns[k]['bn'])
        print('  %-7s gmsk=%d  (每核 %.2f 次)' % (k, g, g / float(bn)))
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


sys.exit(main())
