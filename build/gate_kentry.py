# -*- coding: utf-8 -*-
"""常设门禁：**入口段**（`radius()` 全局函数，即 CORE-END 之后那一整段）本地编译 + 执行。

## 为什么必须有这一道

`build/v2202_suite/run_suite.py`（34 用例）与 `build/v2325_us_tu.py`（37 条）都只编译
`// ======== [CORE-BEGIN] ========` 到 `// ======== [CORE-END] ========` 之间的正文
（`tools/radius_hostsim.py::extract_core`），**入口段一个字都不编**。

⇒ 任何把唯一变量放在 `radius()` 入口里的包（注入段、`SMALL_US` 之外的分支、
`if constexpr` 作用域收尾、`SyncAll`、tiling 读取后的路由），**两道门对它零覆盖**。

**代价实证（2026-12-03）：**
- `v980`（`(float)(<无符号表达式>)`）五门全绿 → 判题机全 8 格 `Compile Error`。
- `v2347-lat4` 第一发：我 splice 的右端点落在 `for` 循环的 `}` 上，`vcAcc` 与守卫行被留在
  `if constexpr` 块外 ⇒ `run_suite.py` **34/34 PASS**，判题机 `radius.cpp:6008:
  use of undeclared identifier 'vcAcc'`，8 格 `Skipped`，整发归零。

## 它做什么

1. 把**同一份 TU** 按真机结构拼起来：`PRELUDE + HELPER + HALF_REF + shim2dt + shim_sort +
   radius_tiling.h + STUBS + CORE 段 + 入口段 + 驱动`；
2. `g++ -O1 -std=c++17` **编译整份 TU**（含入口段）⇒ 语法/作用域/未声明/括号不配**全在这一步暴露**；
3. 真**执行**两个实例：µs（`SMALL_US=1`）与 ms（`SMALL_US=0`），打 shim 计数器与 `out` 的 FNV-1a；
4. 可选 `--base <血统包>`：与血统包的三个 `outsum` **逐位比对** ⇒ 证明本包的改动没有改输出。

## 用法

    python -X utf8 -B build/gate_kentry.py v2347-lat4 --base v2346-vsprice
    python -X utf8 -B build/gate_kentry.py <包名>                 # 只编+跑，不比血统

**退出码 0 = PASS，非 0 = FAIL。`fire_pkg.py` 已经把它焊成第 0 步。**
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
BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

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
// ================= 驱动：直接调 `radius()` 全局入口（真机路径） =================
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

template <typename DT, bool SM, bool CSR>
static void radius_launch(EntryBufs &b) {
    radius<DT, SM, CSR>(reinterpret_cast<GM_ADDR>(b.x), reinterpret_cast<GM_ADDR>(b.y),
                        reinterpret_cast<GM_ADDR>(b.px), reinterpret_cast<GM_ADDR>(b.py),
                        reinterpret_cast<GM_ADDR>(b.out), nullptr,
                        reinterpret_cast<GM_ADDR>(b.tl));
}

int main() {
    g_k_bn = 1; g_k_bid = 0;

    // ---- ① µs 实例（SMALL_US=1）----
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

    // ---- ② ms 实例（SMALL_US=0）----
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

    // ---- ③ 判题机 µs 四格拓扑：blockDim = 20，每核一次 ----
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


def _load(pkg):
    kp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    tp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius_tiling.h')
    if not os.path.isfile(kp):
        raise SystemExit('包不存在: %s' % kp)
    if not os.path.isfile(tp):
        raise SystemExit('缺 radius_tiling.h: %s' % tp)
    return io.open(kp, encoding='utf-8', newline='').read(), tp


def _compose(pkg, src, tiling_path):
    if BEGIN not in src or END not in src:
        raise SystemExit('找不到 [CORE-BEGIN]/[CORE-END] 标记（入口段无法定位）')
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    tail = src.split(END, 1)[1].replace('}  // namespace', '', 1)
    til = io.open(tiling_path, encoding='utf-8', newline='').read().replace('#pragma once', '')
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    _OLD = 'static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));'
    if shim.count(_OLD) == 1:
        shim = shim.replace(_OLD,
                            'static thread_local unsigned char g_vec_ub[192 * 1024] '
                            '__attribute__((aligned(32)));')
    shim_sort = io.open(os.path.join(HERE, 'v2202_suite', 'shim_sort.h'), encoding='utf-8').read()
    return '\n'.join([
        '// 自动生成，勿手改（build/gate_kentry.py）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        shim, shim_sort,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        til, STUBS, core, tail, MAIN,
    ])


def build_and_run(pkg):
    src, tiling_path = _load(pkg)
    text = _compose(pkg, src, tiling_path)
    outd = os.path.join(tempfile.gettempdir(), '_gate_kentry')
    os.makedirs(outd, exist_ok=True)
    tu = os.path.join(outd, '_tu_%s.cpp' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    exe = os.path.join(outd, '_%s.exe' % pkg)
    p = subprocess.run([ab.GXX, '-O1', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        err = ((p.stdout or '') + (p.stderr or '')).strip().splitlines()
        #   只留 error/undefined/未声明 这几类，避免刷屏
        keep = [ln for ln in err if 'error' in ln or 'undefined' in ln
                or 'undeclared' in ln or 'expected' in ln]
        raise SystemExit('编译失败（入口段过不了编译器）—— 判题机会是 Compile Error：\n'
                         + '\n'.join((keep or err)[:40]))
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        raise SystemExit('本地执行失败 rc=%d\n%s\n%s' % (r.returncode, r.stdout, r.stderr))
    kv = {}
    for ln in (r.stdout or '').splitlines():
        m = re.match(r'KV (\S+) (\S+)', ln)
        if m:
            kv[m.group(1)] = m.group(2)
    return kv


def main():
    args = [a for a in sys.argv[1:]]
    if not args:
        raise SystemExit('用法: python -X utf8 -B build/gate_kentry.py <包名> [--base <血统包>]')
    pkg = args[0]
    base = None
    if '--base' in args:
        i = args.index('--base')
        base = args[i + 1] if i + 1 < len(args) else None

    print('=' * 96)
    print('[gate_kentry] 入口段编译 + 执行   pkg=%s   base=%s' % (pkg, base or '(无)'))
    print('=' * 96)

    kv = build_and_run(pkg)
    print('[编译] 整份 TU（含入口段）编译通过 —— 这一道 `run_suite.py` / `v2325_us_tu.py` 都不做')
    for k in ('us.vec', 'us.bar', 'us.sf', 'us.wait', 'us.get',
              'ms.vec', 'ms.bar', 'ms.sf', 'ms.wait', 'ms.get',
              'bn20.vec', 'bn20.bar', 'bn20.sf', 'bn20.wait', 'bn20.get'):
        print('   %-12s %s' % (k, kv.get(k)))

    bad = 0
    if base:
        kvb = build_and_run(base)
        print('[血统] %s' % base)
        for nm in ('us.outsum', 'ms.outsum', 'bn20.outsum'):
            same = kv.get(nm) == kvb.get(nm)
            print('   %-12s %s  vs 血统 %s   %s'
                  % (nm, kv.get(nm), kvb.get(nm), '逐位相同' if same else '**不同**'))
            if not same:
                print('   !! %s 不同 ⇒ 本包的改动改了输出，除非 NOTES 里已预登记这就是目的'
                      '（注入类仪器包允许不同，请在 NOTES 写明）' % nm)
                bad += 1

    # 结构性硬检：µs 实例的计数器必须都读得到；ms 实例若被 `if constexpr` 丢弃，允许为 0
    for nm in ('us.vec', 'us.bar', 'us.sf', 'us.wait', 'us.get',
               'ms.vec', 'ms.bar', 'ms.sf', 'ms.wait', 'ms.get'):
        if kv.get(nm) is None:
            print('   !! 缺计数器 %s' % nm)
            bad += 1

    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    print('盲点（本地永远验不出，必须靠判题机）：① 平台是否把某个 tiling 字段搬到 kernel'
          '（`v2345`：offset 48 被截断）；② 32 B 写粒度对齐（`v1710` 那类）；'
          '③ `tiling_key_*.h` 的宏能不能编译（门禁对它是变参宏，吞掉一切）。')
    return 0 if bad == 0 else 1


sys.exit(main())
