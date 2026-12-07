# -*- coding: utf-8 -*-
"""v2346-vsprice 的**入口段**本地编译+执行检验（新建脚本，不是常设门禁）。

为什么必须另建：
  `build/v2202_suite/run_suite.py` 与 `build/v2325_us_tu.py` 两道门都只编译
  `// [CORE-BEGIN] .. [CORE-END]` 之间的正文（`tools/radius_hostsim.py::extract_core`），
  而本包的**唯一变量**（`constexpr uint32_t VC_K` 那段注入体）落在 CORE-END **之后**
  （`radius()` 全局函数入口）⇒ 两道门对它 **零覆盖**。本脚本补这一块。

做法：**同一份 TU 编两遍**——原文（`VC_K = 256u`）与把那一格改写成 `VC_K = 0u` 的副本，
补上真机才有的一小撮宏，然后各自：
  ① 直接调 `radius<float, true, false>()`（µs 实例）与 `radius<float, false, false>()`（ms 实例）；
  ② 打印 shim 计数器（`g_n_vec` / `g_n_bar` / `g_n_sf` / `g_n_wait` / `g_n_get`）与 out 的 FNV-1a；
  ③ Python 侧逐项做差 ⇒ 判据：
       us.vec 差 == VC_K + 1        （1 条 Duplicate + VC_K 条 Adds）
       us.sf  差 == VC_K
       us.wait 差 == VC_K           （⇒ 真的做了 VC_K 次 V→S 往返，一条都没被优化掉）
       us.get 差 == VC_K
       us.bar 差 == 0               （循环体内无屏障：V→S 由 SetFlag/WaitFlag 承担）
       ms.*   差 == 0               （`if constexpr (SMALL_US)` 把整段丢弃）
       bn20.* 差 == 20 × 上面各项    （判题机 µs 四格 `blockDim = 20` 的拓扑）
       outsum 两次构建**逐位相同**   （8/8 Pass 的本地依据）

⚠️ 本机 shim **证明不了**"平台会把某个 tiling 字段搬到 kernel"——v2345 就是死在这条盲点上
   （`probeMode` 在 offset 48，判题机把它截断了）。本包**不依赖任何 tiling 字段**（K 是编译期常量），
   所以这条盲点对它是**零风险**，这也是换设计的最大好处。

用法: python -X utf8 -B build/vsprice_kentry_check.py v2346-vsprice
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
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2346-vsprice'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
TILING = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
assert os.path.isfile(KERNEL), KERNEL

BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

src = io.open(KERNEL, encoding='utf-8', newline='').read()
assert BEGIN in src and END in src
core = src.split(BEGIN, 1)[1].split(END, 1)[0]
tail = src.split(END, 1)[1]
tail_wo_ns = tail.replace('}  // namespace', '', 1)
til = io.open(TILING, encoding='utf-8', newline='').read().replace('#pragma once', '')
shim = io.open(ab.SHIM, encoding='utf-8').read()
_OLD = 'static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));'
assert shim.count(_OLD) == 1
shim = shim.replace(_OLD, 'static thread_local unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));')
shim_sort = io.open(os.path.join(HERE, 'v2202_suite', 'shim_sort.h'), encoding='utf-8').read()

VC_K_LINE = 'constexpr uint32_t VC_K = 256u;'
assert tail.count(VC_K_LINE) == 1, '找不到 VC_K 声明行（本包的唯一变量锚点）'

STUBS = r'''
// ---- 真机由 kernel_operator.h / 框架提供的少量符号（本 TU 的最小替代）----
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
// ================= 驱动：直接调 `radius()` 全局入口（真机路径），打 KV 行 =================
struct EntryBufs {
    alignas(64) float x[8192];
    alignas(64) float y[8192];
    alignas(64) int64_t px[2];
    alignas(64) int64_t py[2];
    alignas(64) int64_t out[2 * 64 * 64];
    alignas(64) uint32_t tl[12];
};

static void fill(EntryBufs &b, uint32_t n, uint32_t m, uint32_t d, uint32_t k,
                 uint32_t bx, uint32_t by, uint32_t fp16, uint32_t ign, float r) {
    for (uint32_t i = 0; i < n * d; ++i) b.x[i] = (float)((int32_t)(i * 37 % 97)) * 0.13f;
    for (uint32_t i = 0; i < m * d; ++i) b.y[i] = (float)((int32_t)(i * 53 % 89)) * 0.11f + 0.5f;
    b.px[0] = 0; b.px[1] = (int64_t)n;
    b.py[0] = 0; b.py[1] = (int64_t)m;
    for (uint32_t i = 0; i < 2 * 64 * 64; ++i) b.out[i] = -12345;
    b.tl[0] = n; b.tl[1] = m; b.tl[2] = d; b.tl[3] = k; b.tl[4] = bx; b.tl[5] = by;
    b.tl[6] = fp16; b.tl[7] = ign;
    union { float f; uint32_t u; } c; c.f = r * r; b.tl[8] = c.u;
    c.f = r; b.tl[9] = c.u;
    b.tl[10] = 0u;   // spin  （v2125 已钉死为 0；本包**不碰**它）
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

int main() {
    g_k_bn = 1; g_k_bid = 0;

    // ---- ① µs 实例（SMALL_US=1）：一次运行的全部计数器 ----
    {
        static EntryBufs a;
        fill(a, 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f);
        const long long v = AscendC::g_n_vec,  b = AscendC::g_n_bar;
        const long long f = AscendC::g_n_sf,   w = AscendC::g_n_wait;
        const long long t = AscendC::g_n_get;
        radius_launch<float, true, false>(a);
        kv("us.vec",  AscendC::g_n_vec  - v);
        kv("us.bar",  AscendC::g_n_bar  - b);
        kv("us.sf",   AscendC::g_n_sf   - f);
        kv("us.wait", AscendC::g_n_wait - w);
        kv("us.get",  AscendC::g_n_get  - t);
        kvh("us.outsum", fnv(a.out, sizeof(a.out)));
    }

    // ---- ② ms 实例（SMALL_US=0）：整段必须被 `if constexpr` 丢弃 ----
    {
        static EntryBufs a;
        fill(a, 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f);
        const long long v = AscendC::g_n_vec,  b = AscendC::g_n_bar;
        const long long f = AscendC::g_n_sf,   w = AscendC::g_n_wait;
        const long long t = AscendC::g_n_get;
        radius_launch<float, false, false>(a);
        kv("ms.vec",  AscendC::g_n_vec  - v);
        kv("ms.bar",  AscendC::g_n_bar  - b);
        kv("ms.sf",   AscendC::g_n_sf   - f);
        kv("ms.wait", AscendC::g_n_wait - w);
        kv("ms.get",  AscendC::g_n_get  - t);
        kvh("ms.outsum", fnv(a.out, sizeof(a.out)));
    }

    // ---- ③ 判题机 µs 四格拓扑：blockDim = 20，每核一次 ⇒ Δ 必须是 20 倍 ----
    {
        static EntryBufs a[20];
        for (int i = 0; i < 20; ++i) fill(a[i], 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f);
        g_k_bn = 20;
        const long long v = AscendC::g_n_vec,  b = AscendC::g_n_bar;
        const long long f = AscendC::g_n_sf,   w = AscendC::g_n_wait;
        const long long t = AscendC::g_n_get;
        for (int i = 0; i < 20; ++i) { g_k_bid = i; radius_launch<float, true, false>(a[i]); }
        kv("bn20.vec",  AscendC::g_n_vec  - v);
        kv("bn20.bar",  AscendC::g_n_bar  - b);
        kv("bn20.sf",   AscendC::g_n_sf   - f);
        kv("bn20.wait", AscendC::g_n_wait - w);
        kv("bn20.get",  AscendC::g_n_get  - t);
        uint64_t h = 1469598103934665603ULL;
        for (int i = 0; i < 20; ++i) {
            const unsigned char *s = (const unsigned char *)a[i].out;
            for (size_t j = 0; j < sizeof(a[i].out); ++j) { h ^= (uint64_t)s[j]; h *= 1099511628211ULL; }
        }
        kvh("bn20.outsum", h);
        g_k_bn = 1; g_k_bid = 0;
    }
    return 0;
}
'''


def compose():
    parts = [
        '// 自动生成，勿手改（build/vsprice_kentry_check.py）  pkg=%s' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        shim,
        shim_sort,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        til,
        STUBS,
        core,
        tail_wo_ns,
        MAIN,
    ]
    return '\n'.join(parts)


def build(tag, kern_text):
    outd = os.path.join(tempfile.gettempdir(), '_vsprice_kentry')
    os.makedirs(outd, exist_ok=True)
    tu = os.path.join(outd, '_tu_%s_%s.cpp' % (PKG, tag))
    text = '\n'.join([
        '// 自动生成（build/vsprice_kentry_check.py）  pkg=%s tag=%s' % (PKG, tag),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        shim, shim_sort,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        til, STUBS,
        kern_text.split(BEGIN, 1)[1].split(END, 1)[0],
        kern_text.split(END, 1)[1].replace('}  // namespace', '', 1),
        MAIN,
    ])
    text = text.replace(
        'int main() {',
        'template <typename DT, bool SM, bool CSR>\n'
        'static void radius_launch(EntryBufs &b) {\n'
        '    radius<DT, SM, CSR>(reinterpret_cast<GM_ADDR>(b.x), reinterpret_cast<GM_ADDR>(b.y),\n'
        '                        reinterpret_cast<GM_ADDR>(b.px), reinterpret_cast<GM_ADDR>(b.py),\n'
        '                        reinterpret_cast<GM_ADDR>(b.out), nullptr,\n'
        '                        reinterpret_cast<GM_ADDR>(b.tl));\n'
        '}\n\n'
        'int main() {', 1)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    exe = os.path.join(outd, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O1', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（tag=%s，入口段没能过编译器）' % tag)
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    kv = {}
    for ln in (r.stdout or '').splitlines():
        m = re.match(r'KV (\S+) (\S+)', ln)
        if m:
            kv[m.group(1)] = m.group(2)
    return kv


def main():
    k256 = build('k256', src)
    #  把编译期常量改成 0 编第二份（`VC_K` 是本包唯一的注入开关）
    k0 = build('k0', src.replace(VC_K_LINE, 'constexpr uint32_t VC_K = 0u;'))

    print('%-12s %12s %12s %10s' % ('metric', 'VC_K=256', 'VC_K=0', 'delta'))
    bad = 0

    def row(name, exp=None):
        nonlocal bad
        a, b = k256.get(name), k0.get(name)
        if a is None or b is None:
            print('  !! 缺计数器 %s' % name)
            bad += 1
            return None
        d = int(a) - int(b)
        print('%-12s %12s %12s %10d' % (name, a, b, d))
        if exp is not None and d != exp:
            print('  !! %s 差值 %d，期望 %d' % (name, d, exp))
            bad += 1
        return d

    row('us.vec', 256)          # 差 = 256 条 Adds（`Duplicate` 两份构建都编，抵消）
    row('us.bar', 0)            # 循环体内无屏障（V→S 由 SetFlag/WaitFlag 承担）
    row('us.sf', 256)           # 256 次 V→S 的 SetFlag
    row('us.wait', 256)         # 256 次 V→S 的 WaitFlag  ⇒ 256 次真往返，无一被优化掉
    row('us.get', 256)          # 256 次标量回读
    row('ms.vec', 0)            # ms 实例整段不实例化
    row('ms.bar', 0)
    row('ms.sf', 0)
    row('ms.wait', 0)
    row('ms.get', 0)
    row('bn20.vec', 20 * 256)   # 20 个核各一次（判题机 µs 四格拓扑）
    row('bn20.bar', 0)
    row('bn20.sf', 20 * 256)
    row('bn20.wait', 20 * 256)
    row('bn20.get', 20 * 256)

    for nm in ('us.outsum', 'ms.outsum', 'bn20.outsum'):
        same = k256.get(nm) == k0.get(nm)
        print('%-12s %s  (VC_K=0 逐位相同: %d)' % (nm, k256.get(nm), int(same)))
        if not same:
            print('  !! %s 不同 ⇒ 注入段改了输出' % nm)
            bad += 1

    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    print('盲点（本地永远验不出）：平台是否把某个 tiling 字段搬到 kernel —— 本包不依赖任何 tiling 字段，'
          'K 是编译期常量，故与 v2345 那次事故（offset 48 被截断）无关。')
    return 0 if bad == 0 else 1


sys.exit(main())
