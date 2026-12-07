# -*- coding: utf-8 -*-
"""v2345-veccost 的**入口段**本地编译+执行检验（新建脚本，不是常设门禁）。

为什么必须另建：
  `build/v2202_suite/run_suite.py` / `build/v2325_us_tu.py` / `build/v1032_pc.py` 三道门都只
  编译 `// [CORE-BEGIN] .. [CORE-END]` 之间的正文（`tools/radius_hostsim.py::extract_core`），
  而本包的**唯一变量**全部落在 CORE-END **之后**（`radius()` 全局函数入口）。
  ⇒ 三道门对本包改动的编译覆盖率是 **0**（CORE 段与 v2335 逐字节相同）。

本脚本补这一块：把 CORE 段 + CORE-END 之后的正文（`RadiusDivT` / `RadiusRunSegs` / `radius()`）
拼进同一个 TU，补上真机才有的一小撮宏，然后
  ① 编译（= 判题机之前唯一一次"这段代码能不能过编译器"的检验）；
  ② 直接调用 `radius<float, true, false>()`（µs 实例）与 `radius<float, false, false>()`（ms 实例），
     用 shim 自带的计数器证明 "tiling 第 13 格 → K → 恰好 K 组 op+屏障"，并且 **out 逐位不变**；
  ③ 证明 `probeMode == 0` 与 `probeMode == K` 的 out 逐字节相同（8/8 Pass 的本地依据）。

用法: python -X utf8 -B build/veccost_kentry_check.py v2345-veccost
"""
import io
import os
import struct
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, 'research', '2dtile'))
import ab2dt as ab  # noqa: E402

SIM = ab.SIM
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2345-veccost'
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
# 与 `build/v2202_suite/run_suite.py` 同口径：排序链 shim（Sort32 / MrgSort / MrgSortSrcList /
# RadiusSortPoolG / Cast(float<-int32)）单独一个文件，靠 V2202_SHIM_INLINED 跳过重复 include。
shim_sort = io.open(os.path.join(HERE, 'v2202_suite', 'shim_sort.h'), encoding='utf-8').read()

STUBS = r'''
// ---- 真机由 kernel_operator.h / 框架提供的少量符号（本 TU 的最小替代）----
//   只为让 `radius()` 全局入口这一段的正文过编译器 / 能被执行；全部落在计数器桩上，
//   不改变任何语义（`SyncAll` 在单线程 TU 里是空操作，`MTE2_S` 与 `MTE2_V` 在本桩里同义）。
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
// ================= 驱动：直接调 `radius()` 全局入口（真机路径），比对 out + 读 shim 计数器 =================
struct EntryBufs {
    alignas(64) float x[8192];
    alignas(64) float y[8192];
    alignas(64) int64_t px[2];
    alignas(64) int64_t py[2];
    alignas(64) int64_t out[2 * 64 * 64];
    alignas(64) uint32_t tl[13];
};

static void fill(EntryBufs &b, uint32_t n, uint32_t m, uint32_t d, uint32_t k,
                 uint32_t bx, uint32_t by, uint32_t fp16, uint32_t ign,
                 float r, uint32_t probe) {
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
    b.tl[12] = probe;
}

int main() {
    int bad = 0;
    const long long v0 = AscendC::g_n_vec, b0 = AscendC::g_n_bar;
    const long long f0 = AscendC::g_n_sf,  w0 = AscendC::g_n_wait;

    // ---- ① µs 实例（SMALL_US=1）：K = 0 / 32 / 128 / 512 / 2048 ----
    //      判据：Δvec == Δbar == K+1（1 条 Duplicate + K 条 Adds + 初值屏障 + K 道屏障），
    //            Δsf == Δwait == 1（一条 V_S），且 out 与 K=0 逐字节相同。
    const uint32_t KS[5] = {0u, 32u, 128u, 512u, 2048u};
    EntryBufs ref;
    fill(ref, 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f, 0u);
    g_k_bn = 1; g_k_bid = 0;
    radius_launch<float, true, false>(ref);
    const long long baseV = AscendC::g_n_vec - v0, baseB = AscendC::g_n_bar - b0;
    const long long baseF = AscendC::g_n_sf - f0,  baseW = AscendC::g_n_wait - w0;
    printf("[us ] K=    0  vec=%lld bar=%lld sf=%lld wait=%lld   (基线)\n", baseV, baseB, baseF, baseW);
    for (int t = 1; t < 5; ++t) {
        EntryBufs cur;
        fill(cur, 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f, KS[t]);
        const long long va = AscendC::g_n_vec, ba = AscendC::g_n_bar;
        const long long fa = AscendC::g_n_sf,  wa = AscendC::g_n_wait;
        radius_launch<float, true, false>(cur);
        const long long dv = AscendC::g_n_vec - va, db = AscendC::g_n_bar - ba;
        const long long ds = AscendC::g_n_sf - fa, dw = AscendC::g_n_wait - wa;
        const bool outSame = (memcmp(cur.out, ref.out, sizeof(ref.out)) == 0);
        // 单次运行的**总量** = thin 路自身工作量（= K=0 那次的总量） + (K 组 + 1 条 Duplicate)
        const long long expV = baseV + (long long)KS[t] + 1;
        const long long expB = baseB + (long long)KS[t] + 1;
        const long long expF = baseF + 1, expW = baseW + 1;
        printf("[us ] K=%5u  vec=%lld (exp %lld)  bar=%lld (exp %lld)  sf=%lld (exp %lld)  wait=%lld  out==K0:%d\n",
               KS[t], dv, expV, db, expB, ds, expF, dw, (int)outSame);
        if (dv != expV || db != expB || ds != expF || dw != expW) { printf("   !! 注入组数不符\n"); bad++; }
        if (!outSame) { printf("   !! out 被改动\n"); bad++; }
    }

    // ---- ② 每核一次（判题机 bn=20 的 µs 四格拓扑）：20 个核各跑一次 ⇒ Δ 必须是 20 倍 ----
    {
        static EntryBufs a[20], c[20];   // 20 份 ~100 KB ⇒ 必须静态，别放栈上
        for (int i = 0; i < 20; ++i) {
            fill(a[i], 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f, 0u);
            fill(c[i], 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f, 32u);
        }
        g_k_bn = 20;
        const long long v1 = AscendC::g_n_vec, b1 = AscendC::g_n_bar;
        for (int i = 0; i < 20; ++i) { g_k_bid = i; radius_launch<float, true, false>(a[i]); }
        const long long v2 = AscendC::g_n_vec, b2 = AscendC::g_n_bar;
        for (int i = 0; i < 20; ++i) { g_k_bid = i; radius_launch<float, true, false>(c[i]); }
        const long long v3 = AscendC::g_n_vec, b3 = AscendC::g_n_bar;
        bool same = true;
        for (int i = 0; i < 20; ++i) { if (memcmp(a[i].out, c[i].out, sizeof(a[i].out))) same = false; }
        printf("[us bn=20] K=0 ⇒ vec=%lld bar=%lld ; K=32 批次再多 %lld/%lld (exp 660/660) ; out 全同:%d\n",
               v2 - v1, b2 - b1, (v3 - v2) - (v2 - v1), (b3 - b2) - (b2 - b1), (int)same);
        if ((v3 - v2) - (v2 - v1) != 20 * 33 || (b3 - b2) - (b2 - b1) != 20 * 33 || !same) {
            printf("   !! 每核一次/out 不变 不成立\n"); bad++;
        }
        g_k_bn = 1; g_k_bid = 0;
    }

    // ---- ③ ms 实例（SMALL_US=0）：K 必须**一组都不跑**（`if constexpr` 把整段丢弃）----
    {
        EntryBufs a1, a2;
        fill(a1, 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f, 0u);
        fill(a2, 2048u, 32u, 3u, 32u, 1u, 1u, 0u, 0u, 1.0f, 32u);
        const long long va = AscendC::g_n_vec, ba = AscendC::g_n_bar;
        radius_launch<float, false, false>(a1);
        const long long dv1 = AscendC::g_n_vec - va, db1 = AscendC::g_n_bar - ba;
        const long long va2 = AscendC::g_n_vec, ba2 = AscendC::g_n_bar;
        radius_launch<float, false, false>(a2);
        const long long dv2 = AscendC::g_n_vec - va2, db2 = AscendC::g_n_bar - ba2;
        printf("[ms ] K=    0  vec=%lld bar=%lld\n", dv1, db1);
        printf("[ms ] K=   32  vec=%lld bar=%lld   (期望与 K=0 逐位相同：probe 被 if constexpr 丢弃)\n", dv2, db2);
        if (dv2 != dv1 || db2 != db1) { printf("   !! ms 实例仍注入了 probe\n"); bad++; }
    }
    printf("RESULT: %s\n", bad == 0 ? "PASS" : "FAIL");
    return bad == 0 ? 0 : 1;
}
'''


def compose():
    parts = [
        '// 自动生成，勿手改（build/veccost_kentry_check.py）  pkg=%s' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        shim,
        shim_sort,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        til,
        STUBS,
        # 与三道门同口径：CORE 段在**全局作用域**编译（原文 L9 的 `namespace {` 在 CORE 之外，
        #   本 TU 不复制它；CORE-END 之后的首行 `}  // namespace` 相应去掉 ⇒ 入口段落在全局作用域，
        #   对"能不能编译 / 能不能执行"没有影响）。
        core,
        tail_wo_ns,
        MAIN,
    ]
    return '\n'.join(parts)


def main():
    outd = os.path.join(tempfile.gettempdir(), '_veccost_kentry')
    os.makedirs(outd, exist_ok=True)
    tu = os.path.join(outd, '_tu_%s.cpp' % PKG)
    text = compose()
    # 入口调用的包装（模板参数写在调用点，避免再改被检正文）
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
    exe = os.path.join(outd, '_%s.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O1', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（入口段没能过编译器）')
    print('编译 OK: %s' % exe)
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    sys.stdout.write(r.stdout or '')
    sys.stderr.write(r.stderr or '')
    return r.returncode


sys.exit(main())
