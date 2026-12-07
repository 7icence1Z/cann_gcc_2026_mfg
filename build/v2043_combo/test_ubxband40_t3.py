# =====================================================================
# [v2043] c6 `RadiusC6UbXBand` `bn=40` 13 用例门禁（包名走 argv，只改排序族计数口径）
#   冻结脚本写死排序族调用点 3/3/1（v2032b 血统）；本包含 v2041 CSR v3 臂 ⇒ 合法 4/4/2。
#   冻结门禁的逐字副本，由 build/v2043_combo/make_adapted_tests.py 生成，勿手改。
# =====================================================================
# =====================================================================
# [v2036 私有验证] 只为一件事存在：证明 `RadiusC6UbXBand`（1D x 分桶 UB-CSR 窄带臂）
#   **真的被走到、真的剪了枝、且逐槽与标量 golden 完全一致**。
#
#   ⚠️ 常设五道门全部跑 `bn = 1`，而本臂在 `bn <= 0` 时 fail-closed（一个字节都不写）
#   ⇒ 五门对它**零覆盖**（AGENTS §9 第 ⑳ 条）。本脚本因此用 `bn = 40`（判题拓扑）驱动
#   真入口 `radius<DT_X, false>()`，并按 `a.bid` 分核记账。
#
#   注入的计数器（`g_x_per[bid][k]`）：
#     [0] 进臂核数（= 走完全套 fail-closed 闸、真跑分桶的核数）      ← 正常档应为 40
#     [1] 本核处理的查询数（Σ == m 才算没漏/没重）
#     [2] Σ 实际扫描 lane（合并连续扫的 Σ cl）⇒ avg_len = [2]/[1]（剪枝率 = 1 − avg_len/alN）
#     [3] Σ 每查询取出的候选个数（未截断前，<= 3k）
#     [4] 被截断的桶数（`taken >= k` ⇒ 该桶的 first-K 被 k 截过）
#     [5] 单桶查询数（`bLo == bHi`）
#   另记 `g_x_nb[bid]`（本核算出的桶数）与 `g_x_minv/maxv/span/r`（证明 min/max 归约正确）。
#
#   判据（全部必须成立）：
#     · `diff = 0` 且 `miss(unwritten) = 0`（第一契约：逐槽与 golden 相同）
#     · 正常档 `enter == 40`、`Σ[1] == m`（不空炮、不漏查询）
#     · `avg_len < n / 2`（剪枝真的发生）
#     · 退化/宽带两档 `enter == 0` 且 `diff == 0`（fail-closed 必退回基线，语义不变）
#
# 用法: python -X utf8 -B build\v2036_c6_ubxband\test_ubxband40.py [pkg]
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
DRV_DIR = os.path.join(ROOT, 'build', 'v1978_all8')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2036-c6-ubxband'
GXX = r'C:\mingw64\bin\g++.exe'
DRV = os.path.join(ROOT, 'build', 'v1994_tb4', 'drv_tb4.cpp')      # 64 B 对齐版驱动

spec = importlib.util.spec_from_file_location(
    'ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

# ---- 用例：name, n, m, d, k, r, half, seed, kind ---------------------
CASES = [
    #   n 四档 × k 五档 × 三密度（`cloud(half=32)` 的 x/y 域 = [-16, 16] ⇒ span ≈ 32）
    ('a-n512-k1-sparse',    512, 2048, 2,  1, 0.9,  32, 9301, 'cloud'),
    ('b-n2000-k7-med',     2000, 2048, 2,  7, 0.5,  32, 9302, 'cloud'),
    ('c-n4096-k15-c6like', 4096, 2048, 2, 15, 1.2,  32, 9303, 'cloud'),   # span/r ≈ 26.4 = c6
    ('d-n8192-k31-dense',  8192, 2048, 2, 31, 1.2,  32, 9304, 'cloud'),   # h ≈ 37 > k ⇒ 强截断
    ('e-n8192-k25-tiny',   8192, 2048, 2, 25, 0.35, 32, 9305, 'cloud'),   # h ≈ 3 ≪ k，nb 顶到 61
    ('f-n6000-k31-vdense', 6000, 2048, 2, 31, 2.6,  32, 9306, 'cloud'),   # h ≈ 160 ⇒ 截断 + 三桶
    ('g-n8192-k7-verydense', 8192, 2048, 2, 7, 3.0, 32, 9307, 'cloud'),
    #   退化：x 全同 ⇒ span == 0 ⇒ 必须 fail-closed 退回基线且逐槽正确
    ('h-degen-span0',      2048, 2048, 2,  7, 0.5,   3, 9308, 'same'),
    #   共线：y 全同、x 撑开（span > 0 ⇒ 本臂接管；只考 1D 一维剪枝的正确性）
    ('i-collinear-y0',     8192, 2048, 2, 15, 1.2,  32, 9309, 'colin'),
    #   宽带反例：2r = 200 ≫ span/2 ⇒ 本臂 fail-closed，必须由基线臂接管
    ('j-wide-fallback',    4097, 2048, 2,  7, 100.0, 4, 9310, 'cloud'),
    #   k % 8 == 0 档 ⇒ 本臂必须 fail-closed（走 `Process()` 快路），逐槽仍须与 golden 相同
    ('k-k32-fallback',     8192, 2048, 2, 32, 1.2,  32, 9311, 'cloud'),
    #   nb 被钳到上限 32（r 小 ⇒ 几何桶数 61）：每桶 ~256 点
    ('l-nb32-clamp',       8192, 2048, 2,  9, 0.55, 32, 9312, 'cloud'),
    #   窄桶 / 多块：nb ≈ 8 ⇒ tot ≈ 3072 > CHQ(2048) ⇒ 强制 2 块（有桶跨块边界）
    ('m-2chunk-r39',       8192, 2048, 2, 31, 3.90, 32, 9313, 'cloud'),
]


def make_case(name, n, m, d, k, r, half, seed, kind):
    import numpy as np
    rng = np.random.default_rng(seed)
    if kind == 'cloud':
        gx = ab.cloud(rng, n, d, half)
        gy = ab.cloud(rng, m, d, half)
    elif kind == 'same':
        gx = np.zeros((n, 2), dtype=np.float32)
        gy = np.zeros((m, 2), dtype=np.float32)
        #   查询散布在原点附近，点集也全在原点 ⇒ 每条查询都命中同一个 n 点的团簇。
        gy[:, 0] = (rng.integers(-2, 3, size=m) * 0.25).astype(np.float32)
        gy[:, 1] = (rng.integers(-2, 3, size=m) * 0.25).astype(np.float32)
    elif kind == 'colin':
        gx = ab.cloud(rng, n, d, half)
        gx[:, 1] = 0.0
        gy = ab.cloud(rng, m, d, half)
        gy[:, 1] = 0.0
    else:
        raise SystemExit('bad kind')
    px, py = [0, n], [0, m]
    return REF._mk_case(gx, gy, r, k, px, py, ignore_same=False, dtype='f32')


with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
    shim = f.read()

# ---- [v2036 test-only] 排序族最小桩 ----
#   血统包 v2032b 的 CSR/排池分支用了 `Sort32` / `MrgSortSrcList` / 6 参 `MrgSort`，
#   而 `shim2dt.h` 没有排序模型（AGENTS「仪器现状」明写）⇒ 不补桩整份 kernel 编不过
#   （`build/v1932_sort32/shim_sort32.h` 的桩签名与 v2032b 的调用式**不同**，实测直接编不过）。
#   被测支路 `RadiusC6UbXBand` 只在 `USE_CSR == 0` 的实例里被实例化，c6 单批永远不进排池分支
#   ⇒ 这里用最小桩顶住即可（本脚本**不对排池分支**做任何语义声称）。
SORT_STUB = r'''
// ---- [v2036 test-only] 排序族最小桩（只为让血统包的 CSR/排池分支编得过）----
template <typename T> struct ShimMrgSrc {
    ::AscendC::LocalTensor<T> s0, s1, s2, s3;
    ShimMrgSrc(::AscendC::LocalTensor<T> a, ::AscendC::LocalTensor<T> b,
               ::AscendC::LocalTensor<T> c, ::AscendC::LocalTensor<T> d)
        : s0(a), s1(b), s2(c), s3(d) {}
};
template <typename A, typename B, typename C>
inline void ShimSort32(const ::AscendC::LocalTensor<A> &, const ::AscendC::LocalTensor<B> &,
                       const ::AscendC::LocalTensor<C> &,
                       uint32_t) {}
template <typename A, typename B>
inline void ShimMrgSort(const ::AscendC::LocalTensor<A> &, const ShimMrgSrc<B> &, const uint16_t *,
                        uint32_t *, uint32_t, int32_t) {}
// 补一条 `Cast(float<-int32)`（shim2dt 只有 half<->float；逐字抄 build/v2032_csr_sortpool 同一段）
inline void Cast(::AscendC::LocalTensor<float> dst, const ::AscendC::LocalTensor<int32_t> &src,
                  ::AscendC::RoundMode rm, int32_t count) {
    (void)rm;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}
'''
shim += SORT_STUB
# [v2036 test-only] AscendC::SyncAll() stub
shim += chr(10) + 'namespace AscendC {' + chr(10) + 'inline void SyncAll() {}' + chr(10) + '}' + chr(10)

with io.open(DRV, encoding='utf-8') as f:
    drv_src = f.read()
drv_src = '\n'.join(l for l in drv_src.split('\n') if 'shim_fp16.h' not in l)
# [v2036] entry is a 3-axis template: radius<DT_X, SMALL_US, USE_CSR>
_n = drv_src.count('radius<DT_X, SMALL_US>')
assert _n == 1, _n
drv_src = drv_src.replace('radius<DT_X, SMALL_US>', 'radius<DT_X, SMALL_US, false>')

# [v2036] 整份 kernel（真入口 radius<> / GM_ADDR 在文件头，CORE 段里没有）
with io.open(KERNEL, encoding='utf-8', newline='') as _fk:
    ksrc = _fk.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

# ---- 注入（锚点都是本包独有的 ASCII 纯文本）----
inj = [
    # ⓪ 诊断：min/max 归约的**真实值**（证明归约落点读法正确、span 精确）
    ('const float span = maxX - minX;',
     'const float span = maxX - minX;\n'
     '    g_x_minv[(int)a.bid] = minX; g_x_maxv[(int)a.bid] = maxX;\n'
     '    g_x_span[(int)a.bid] = span; g_x_rv[(int)a.bid] = a.r;'),
    # ① 进臂核数 + 桶数：放在全套 fail-closed 闸之后、第一个 UB 写之前
    ('const float nbF = (float)(int32_t)(nb - 1);',
     'const float nbF = (float)(int32_t)(nb - 1);\n'
     '    ++g_x_per[(int)a.bid][0];\n'
     '    g_x_nb[(int)a.bid] = (long long)nb;'),
    # ② 每查询：查询数 + 实际扫描 lane + 单桶标记
    ('const int32_t bHi = RadiusXbBid((yy0 + rlo - minX) * invCW, 0.0f, nbF);',
     'const int32_t bHi = RadiusXbBid((yy0 + rlo - minX) * invCW, 0.0f, nbF);\n'
     '            ++g_x_per[(int)a.bid][1];\n'
     '            g_x_per[(int)a.bid][5] += (bLo == bHi) ? 1 : 0;'),
    # ③ 每块的向量扫描长度（合并连续扫：Σ cl == tot）
    ('if (cl > CHQ) { cl = CHQ; }',
     'if (cl > CHQ) { cl = CHQ; }\n'
     '                g_x_per[(int)a.bid][2] += (long long)cl;\n'
     '                if (cl > g_x_len_max[(int)a.bid]) { g_x_len_max[(int)a.bid] = cl; }'),
    # ④ 每查询取出的候选个数 / 被 k 截断的桶数（在归并之前**一次**汇总）
    ('            //   ---- 三路归并',
     '            { int32_t _sm = 0; const int32_t _nbs = bHi - bLo + 1;\n'
     '              for (int32_t _s = 0; _s < 3; ++_s) { _sm += cnt3[_s]; }\n'
     '              g_x_per[(int)a.bid][3] += (long long)_sm;\n'
     '              for (int32_t _s = 0; _s < _nbs; ++_s) { g_x_per[(int)a.bid][4] += (cnt3[_s] >= kk32) ? 1 : 0; } }\n'
     '            //   ---- 三路归并'),
]
for old, new in inj:
    assert ksrc.count(old) == 1, ('anchor 不唯一/未找到: %r -> %d' % (old[:56], ksrc.count(old)))
    ksrc = ksrc.replace(old, new)

# ---- 排序族调用式改名（纯测试期改名，只为编得过；见上面 SORT_STUB 的说明）----
import re as _re
_n = len(_re.findall(r'MrgSortSrcList<float>', ksrc))
assert _n in (3, 4), '_n=%d（3=v2032b 血统，4=含 v2041 CSR v3 臂）' % _n
print('  [v2043] MrgSortSrcList<float> 调用点 = %d（冻结脚本写死 3）' % _n)
ksrc = _re.sub(r'MrgSortSrcList<float>', 'ShimMrgSrc<float>', ksrc)
_n = len(_re.findall(r'MrgSort<float, false>\(', ksrc))
assert _n in (3, 4), '_n=%d（3=v2032b 血统，4=含 v2041 CSR v3 臂）' % _n
print('  [v2043] MrgSort<float,false>( 调用点 = %d（冻结脚本写死 3）' % _n)
ksrc = _re.sub(r'MrgSort<float, false>\(', 'ShimMrgSort(', ksrc)
_n = len(_re.findall(r'\bSort32\(u\.spA', ksrc))
assert _n in (1, 2), '_n=%d（1=v2032b 血统，2=含 v2041 CSR v3 臂）' % _n
print('  [v2043] Sort32(u.spA 调用点 = %d（冻结脚本写死 1）' % _n)
ksrc = ksrc.replace('Sort32(u.spA', 'ShimSort32(u.spA')

kpath = os.path.join(OUTD, '_k_%s.cpp' % PKG)
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)

COUNTERS = r'''
struct XBandDump {
    ~XBandDump() {
        fprintf(stderr, "[XB] per-core: bid enter nq sum_len max_len sum_hits trunc single nb\n");
        long long e = 0, nq = 0, sl = 0, nh = 0, tr = 0, sg = 0, mx = 0;
        for (int i = 0; i < 128; ++i) {
            if (g_x_per[i][0] == 0 && g_x_per[i][1] == 0) { continue; }
            fprintf(stderr, "[XB] %3d %5lld %5lld %8lld %7lld %7lld %6lld %5lld %3lld\n", i,
                    g_x_per[i][0], g_x_per[i][1], g_x_per[i][2], g_x_len_max[i],
                    g_x_per[i][3], g_x_per[i][4], g_x_per[i][5], g_x_nb[i]);
            e += g_x_per[i][0]; nq += g_x_per[i][1]; sl += g_x_per[i][2];
            nh += g_x_per[i][3]; tr += g_x_per[i][4]; sg += g_x_per[i][5];
            if (g_x_len_max[i] > mx) { mx = g_x_len_max[i]; }
        }
        fprintf(stderr, "[XB] MINMAX bid0 min=%.6f max=%.6f span=%.6f r=%.6f\n",
                g_x_minv[0], g_x_maxv[0], g_x_span[0], g_x_rv[0]);
        fprintf(stderr, "[XB] SUM enter=%lld nq=%lld sum_len=%lld max_len=%lld sum_hits=%lld trunc=%lld single=%lld nb=%lld\n",
                e, nq, sl, mx, nh, tr, sg, g_x_nb[0]);
    }
};
static XBandDump g_x_dump;
'''

tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
         '// [v2036 test-only] 不定义 FPGATE_LAND（理由见上）',
         shim,
         '// [v2036 test-only] 关掉 shim2dt 自带的 FPGATE_LAND（理由见本段上方注释）',
         '#undef FPGATE_LAND',
         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
         'static long long g_x_per[128][8];', 'static long long g_x_nb[128];',
         'static int g_x_len_max[128];',
         'static float g_x_minv[128], g_x_maxv[128], g_x_span[128], g_x_rv[128];',
         ksrc, drv_src, COUNTERS]
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_probe_%s.exe' % PKG)
p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu,
                    '-I', os.path.join(DRV_DIR, 'inc'),
                    '-I', os.path.join(ROOT, 'tools'),
                    '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                    '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print(p.stdout)
    print(p.stderr)
    sys.exit(1)
print('COMPILE OK')

bad = 0
for (name, n, m, d, k, r, half, seed, kind) in CASES:
    c = make_case(name, n, m, d, k, r, half, seed, kind)
    cpath = os.path.join(OUTD, '_c_%s.txt' % name)
    opath = os.path.join(OUTD, '_o_%s.txt' % name)
    REF.dump_case(c, cpath)
    p = subprocess.run([exe, cpath, opath, '40', '0', 'A', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    got = REF.load_out(opath) if p.returncode == 0 else None
    exp = REF.golden(c, {'excl': 'attr'})
    hits = int((exp[0] >= 0).sum())
    diff = int((got != exp).sum()) if got is not None else -1
    nz = int((got == -123456789).sum()) if got is not None else -1
    line = ''
    mm_line = ''
    for ln in p.stderr.splitlines():
        if '[XB] SUM ' in ln:
            line = ln.strip()
        if '[XB] MINMAX' in ln:
            mm_line = ln.strip()
    kv = {}
    for tok in line.replace('[XB] SUM ', '').split():
        if '=' in tok:
            a_, b_ = tok.split('=', 1)
            kv[a_] = int(b_)
    nq = kv.get('nq', -1)
    avg = (kv.get('sum_len', 0) / nq) if nq else 0.0
    ok = (p.returncode == 0 and diff == 0 and nz == 0)
    want_enter = 0 if name.startswith(('h-', 'j-', 'k-')) else 40
    if kv.get('enter', -1) != want_enter:
        ok = False
    if want_enter == 40:
        if nq != m:
            ok = False
        if avg >= n / 2.0:
            ok = False
    prune = 100.0 * (1.0 - avg / float(n)) if n > 0 else 0.0
    print('  %-22s k=%-3d r=%-6.2f hits=%-7d diff=%-4d miss=%-4d rc=%d  enter=%-3d nq=%-5d '
          'avg_len=%-7.1f (n=%d, prune=%.1f%%)  nb=%-3d trunc=%-4d single=%-4d  %s'
          % (name, k, r, hits, diff, nz, p.returncode, kv.get('enter', -1), nq,
             avg, n, prune, kv.get('nb', -1) if 'nb' in kv else -1,
             kv.get('trunc', -1), kv.get('single', -1), 'PASS' if ok else 'FAIL'))
    print('     %s' % line)
    print('     %s' % mm_line)
    if not ok:
        bad += 1
print('RESULT(test_v2036): %s (%d failed / %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
sys.exit(0 if bad == 0 else 1)
