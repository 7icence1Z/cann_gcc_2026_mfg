# =====================================================================
# [v2046-c6-brcb] c6 专属 `bn=40` 语义 + 密度分布门禁（**新建**，不是常设套件）
#
#   为什么必须另建（AGENTS §4 ⑳ / §9 ⑳）：
#     ① `_suite_us4_sort.py` 里唯一的 c6 形态是 `c6like-b2-n8192-k56`，`k % 8 == 0`
#        ⇒ `RadiusUbDirect` 在 L3219 立刻 return false ⇒ **本包改的那条臂在那一发里一次都没跑**；
#     ② 该套件 `bn` 全是 1/2/20/40，而 c6 臂的分区是 `bid/bn` 全局等分 ⇒ 必须有 `bn=40`；
#     ③ 本包改的三处（Gather 广播 / 静态斜坡写 rowI / 慢路 u0 偏移补丁）分别只在
#        「512 档命中 ≥ k」「批内多行命中」「慢路扫到 u0 ≥ 4 的块」时才执行 ⇒ 必须**按密度铺用例**。
#
#   三列（同一份 DRV，只换内核文本）：
#     A   = v2046-c6-brcb 内核、**不定义** `RADIUS_HAVE_VEC` ⇒ 出厂标量链（golden）
#     B   = v2046-c6-brcb 内核、定义 `RADIUS_HAVE_VEC`、40 线程各一份假 UB ⇒ 本包
#     PAR = v2045-csr-v4 内核、同上（稳定父包）⇒ **A/B 与父包三方逐字节相同**
#
#   判据（缺一不 PASS）：
#     ① `A == B == PAR` 逐字节；
#     ② 必须进臂的用例 40/40 核 `ok=1`；必须退回的用例 40/40 核 `ok=0` 且仍与 golden 相同；
#     ③ `Σnq == m`（分区无缝无叠）、输出哨兵 `-999` 计数 `unwritten0/1 == 0`；
#     ④ 每用例打印**宿主精确分类**的 fast / residual / slow 条数（fp32 逐位同口径），
#        证明三条路都真被铺到（不是"全走 fast、别处没测"）。
#
#   用法： python -X utf8 -B build/v2046_c6/test_c6_gather.py [-v]
# =====================================================================
import importlib.util
import io
import math
import os
import struct
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

PKG_NEW = 'v2046-c6-brcb'
PKG_PAR = 'v2045-csr-v4'
K_NEW = os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp')

DRV = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <climits>
#include <thread>
#include <vector>

// ---- 确定性数据（整数 LCG ⇒ 三列逐位同源）----
static uint64_t g_seed = 1;
static inline uint32_t NextU() {
    g_seed = g_seed * 6364136223846793005ULL + 1442695040888963407ULL;
    return (uint32_t)(g_seed >> 33);
}
static inline float NextF(float lo, float hi) {
    const float u = (float)(int32_t)(NextU() & 16777215u) / 16777216.0f;
    return lo + (hi - lo) * u;
}

// 本臂的分区公式（逐字抄 `RadiusUbDirect` L3226/L3246-3252，只为核对 Σnq == m）
static inline int64_t PartQ0(int64_t mm, int64_t bn, int64_t bid, int64_t qa) {
    const int64_t raw0 = mm * bid / bn;
    int64_t q0 = ((raw0 + qa - 1) / qa) * qa;
    return q0;
}
static inline int64_t PartQ1(int64_t mm, int64_t bn, int64_t bid, int64_t qa) {
    const int64_t raw1 = mm * (bid + 1) / bn;
    int64_t q1 = ((raw1 + qa - 1) / qa) * qa;
    if (q1 > mm) { q1 = mm; }
    return q1;
}

int main(int argc, char **argv) {
    if (argc < 8) { std::fprintf(stderr, "usage: exe out.bin n m k r ign same\n"); return 2; }
    const char *outp = argv[1];
    const int64_t n = std::atoll(argv[2]);
    const int64_t m = std::atoll(argv[3]);
    const int64_t k = std::atoll(argv[4]);
    const float rr = (float)std::atof(argv[5]);
    const int ign = std::atoi(argv[6]);
    const int same = std::atoi(argv[7]);
    const int64_t dd = 2;
    g_seed = 20261127ULL + (uint64_t)(n * 131 + m * 7 + k * 3 + (int64_t)(rr * 100000.0f) + ign * 2 + same);

    std::vector<float> fx((size_t)(n * dd));
    for (int64_t i = 0; i < n; ++i) {
        for (int64_t c = 0; c < dd; ++c) { fx[(size_t)(i * dd + c)] = NextF(-1.0f, 1.0f); }
    }
    std::vector<float> fy((size_t)(m * dd));
    for (int64_t i = 0; i < m; ++i) {
        if (same != 0) {
            // 查询**均匀铺在整条点表上**（`i*n/m`）⇒ 自命中落在每一个 512 块里，
            // 慢路才会真的扫到 u0 = 12 那一块（见用例 `n8192-k31-slowtail`）。
            const int64_t src = (m > 0) ? ((i * n) / m) % n : 0;
            for (int64_t c = 0; c < dd; ++c) { fy[(size_t)(i * dd + c)] = fx[(size_t)(src * dd + c)]; }
        } else {
            for (int64_t c = 0; c < dd; ++c) { fy[(size_t)(i * dd + c)] = NextF(-1.0f, 1.0f); }
        }
    }

    // ---- 对齐：`a.x` 需 32 B、`a.o0/o1` 需 64 B（臂入口 fail-closed 闸 L3195-3197）----
    std::vector<unsigned char> xbuf((size_t)(n * dd * 4) + 64);
    std::vector<unsigned char> ybuf((size_t)(m * dd * 4) + 64);
    unsigned char *xp = xbuf.data();
    unsigned char *yp = ybuf.data();
    while (((uintptr_t)xp & 63u) != 0u) { ++xp; }
    while (((uintptr_t)yp & 63u) != 0u) { ++yp; }
    std::memcpy(xp, fx.data(), (size_t)(n * dd * 4));
    std::memcpy(yp, fy.data(), (size_t)(m * dd * 4));

    std::vector<int64_t> out((size_t)(m * k * 2) + 16, (int64_t)-999);
    int64_t *o0p = out.data();
    while (((uintptr_t)o0p & 63u) != 0u) { ++o0p; }     // 64 B 对齐（int64 ⇒ 8 元素）
    int64_t *o1p = o0p + (size_t)(m * k);

    int64_t px[8] = {0, 0, n, n, n, n, n, n};
    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = 1; a.bx = 1; a.n = n; a.q0 = 0; a.q1 = m;
    a.r2 = rr * rr; a.r = rr; a.ignSame = (ign != 0);
    a.x = xp; a.y = yp; a.px = px; a.py = px;
    a.seg = false; a.probe = false; a.bhead = false;
    a.o0 = o0p; a.o1 = o1p; a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = 1; a.bid = 0;

    // ---- 宿主精确分类（fp32、与内核同一运算次序：Sub→Mul→Mul→Add→`<=`）----
    //   `-ffp-contract=off` 保证不融成 FMA，否则末位可能翻。
    int64_t nfast = 0, nresid = 0, nslow = 0;
    int64_t hsum = 0;
    {
        const int64_t alN = ((n + 511) / 512) * 512;
        const int64_t s2 = (alN < 2048) ? alN : 2048;
        for (int64_t q = 0; q < m; ++q) {
            const float qy0 = fy[(size_t)(q * dd)];
            const float qy1 = fy[(size_t)(q * dd + 1)];
            int64_t h512 = 0, hs2 = 0, hall = 0;
            for (int64_t j = 0; j < n; ++j) {
                const float dx = fx[(size_t)(j * dd)] - qy0;
                const float dy = fx[(size_t)(j * dd + 1)] - qy1;
                const float dxx = dx * dx;
                const float dyy = dy * dy;
                const float d2 = dxx + dyy;
                if (d2 <= a.r2) {
                    ++hall;
                    if (j < 512) { ++h512; }
                    if (j < s2) { ++hs2; }
                }
            }
            hsum += hall;
            if (h512 >= k) { ++nfast; }
            else if (hs2 >= k) { ++nresid; }
            else { ++nslow; }
        }
    }

    const int64_t qa = ((k & 7) == 0) ? 1 : (((k & 3) == 0) ? 2 : (((k & 1) == 0) ? 4 : 8));
    int64_t nqsum = 0, nempty = 0;
    for (int64_t t = 0; t < 40; ++t) {
        const int64_t q0 = PartQ0(m, 40, t, qa);
        const int64_t q1 = PartQ1(m, 40, t, qa);
        if (q1 > q0) { nqsum += q1 - q0; } else { ++nempty; }
    }

#ifdef RADIUS_HAVE_VEC
    std::vector<int> okv(40, 0);
    {
        std::vector<std::thread> th;
        th.reserve(40);
        for (int t = 0; t < 40; ++t) {
            th.emplace_back([&, t] {
                RadiusCoreArgs a2 = a;
                const int64_t q0 = PartQ0(m, 40, t, qa);
                const int64_t q1 = PartQ1(m, 40, t, qa);
                a2.bn = 40; a2.bid = (int64_t)t;
                a2.q0 = q0; a2.q1 = q1;
                const int64_t I64MAX = (int64_t)0x7FFFFFFFFFFFFFFFLL;
                bool ok = RadiusUbDirect<2, false>(a2, q0, q1, 0, I64MAX, 0, I64MAX);
                okv[t] = ok ? 1 : 0;
                if (!ok) {   // 与 `Process()` 同构：一致回退到出厂标量链
                    RadiusRunRange<2, false>(a2);
                }
            });
        }
        for (size_t t = 0; t < th.size(); ++t) { th[t].join(); }
    }
    int nok = 0;
    for (int t = 0; t < 40; ++t) { nok += okv[t]; }
    int64_t unw0 = 0, unw1 = 0;
    for (int64_t t = 0; t < m * k; ++t) {
        if (o0p[(size_t)t] == -999) { ++unw0; }
        if (o1p[(size_t)t] == -999) { ++unw1; }
    }
    std::printf("GATE ok=%d nqsum=%lld exp=%lld emptycore=%lld unw=%lld/%lld"
                " fast=%lld resid=%lld slow=%lld hitsum=%lld\n",
                nok, (long long)nqsum, (long long)m, (long long)nempty,
                (long long)unw0, (long long)unw1,
                (long long)nfast, (long long)nresid, (long long)nslow, (long long)hsum);
#else
    {
        RadiusCoreArgs a2 = a;
        a2.bn = 1; a2.bid = 0; a2.q0 = 0; a2.q1 = m;
        RadiusRunRange<2, false>(a2);
    }
    std::printf("GATE ok=0 nqsum=%lld exp=%lld emptycore=%lld unw=0/0"
                " fast=%lld resid=%lld slow=%lld hitsum=%lld\n",
                (long long)m, (long long)m, (long long)nempty,
                (long long)nfast, (long long)nresid, (long long)nslow, (long long)hsum);
#endif
    FILE *fp = std::fopen(outp, "wb");
    if (fp == NULL) { std::fprintf(stderr, "open fail\n"); return 3; }
    std::fwrite(o0p, sizeof(int64_t), (size_t)(m * k * 2), fp);
    std::fclose(fp);
    return 0;
}
'''


#   `shim2dt.h` 只有 half↔float 的 `Cast`，本内核在 vec 段还用了 `Cast(float←int32)`
#   （`RadiusRangeIter` 的斜坡转 float）。逐字抄 v2045 门禁里那一版补一条。
CAST2 = r'''
namespace AscendC {
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {
    ++g_n_vec; (void)rm;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}
}
'''


#   `RadiusGlobalCSR`（别的臂，vec 段照样会被实例化）还要 `Sort32`/`MrgSort` ⇒ 逐字搬 v2045 门禁
#   用的那份排序桩（`build/v1932_sort32/shim_sort32.h`）；`shim2dt.h` 本身**没有**排序模型。
_S32 = os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h')
with io.open(_S32, encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 排序族桩')
_j = _s32.index('Cast 三族补充')
_sb = _s32[_i:_j]
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
SORT_STUB = (
    '\n// ---- 排序族桩（逐字摘自 build/v1932_sort32/shim_sort32.h）----\n'
    'namespace AscendC {\n'
    'template <typename T>\n'
    'inline long long ShimUbOff(const LocalTensor<T> &t) {\n'
    '    return (long long)(reinterpret_cast<const char *>(t.p)'
    ' - reinterpret_cast<const char *>(g_vec_ub));\n'
    '}\n' + _sb + '\n}\n')
#   真机 CANN 的 `MrgSortSrcList` 带 4 参构造、`MrgSort` 带 6 参重载（父包在判题机 8/8 Pass 用的就是这两种形态）
_S1 = ('template <typename T>\nstruct MrgSortSrcList {\n'
       '    LocalTensor<T> src0;\n    LocalTensor<T> src1;\n'
       '    LocalTensor<T> src2;\n    LocalTensor<T> src3;\n};')
_S2 = ('template <typename T>\nstruct MrgSortSrcList {\n'
       '    LocalTensor<T> src0;\n    LocalTensor<T> src1;\n'
       '    LocalTensor<T> src2;\n    LocalTensor<T> src3;\n'
       '    inline MrgSortSrcList() {}\n'
       '    inline MrgSortSrcList(LocalTensor<T> a, LocalTensor<T> b, '
       'LocalTensor<T> c, LocalTensor<T> d) : src0(a), src1(b), src2(c), src3(d) {}\n};')
if SORT_STUB.count(_S1) != 1:
    raise SystemExit('MrgSortSrcList 锚点命中 %d 次（要求 1）' % SORT_STUB.count(_S1))
SORT_STUB = SORT_STUB.replace(_S1, _S2)
_M6 = """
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
"""
_t = SORT_STUB.rstrip('\n')
if not _t.endswith('}'):
    raise SystemExit('SORT_STUB 尾部不是命名空间闭合')
SORT_STUB = _t[:-1] + _M6 + '}\n'


def compose(kpath, vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    if vec:
        shim += CAST2 + SORT_STUB
    if vec:
        # 40 个线程各一份假 UB（192 KB × 40），否则 40 核共用一个数组 ⇒ 全是假读数。
        # 只改可变全局；`static const bool value` 必须是常量表达式，不能动。
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    core = ab.SIM.extract_core(kpath)
    parts = [
        '// 自动生成，勿手改（build/v2046_c6/test_c6_gather.py）  %s  %s' % (os.path.basename(os.path.dirname(os.path.dirname(kpath))), tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：不在 RADIUS_HAVE_VEC 下 ⇒ 出厂标量链',
        core, DRV,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-ffp-contract=off',
                        '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


#   name                     n     m     k   T(期望命中数)  ign same  期望 ok(40/0)
CASES = [
    ('n512-k17-slow',        512,   400,  17,     4,       0,  0,  40),
    ('n512-k17-fast',        512,   400,  17,    60,       0,  0,  40),
    ('n512-k31-dense',       512,   400,  31,   500,       0,  0,  40),
    ('n513-k7-al1024',       513,   400,   7,     8,       0,  0,  40),
    ('n1024-k5-resid',       1024,  400,   5,     9,       0,  0,  40),
    ('n1024-k9-boundary',    1024,  400,   9,     9,       0,  0,  40),
    ('n2048-k31-resid',      2048,  400,  31,    40,       0,  0,  40),
    ('n2048-k31-slow',       2048,  400,  31,    12,       0,  0,  40),
    ('n2049-k17-al4096',     2049,  400,  17,    25,       0,  0,  40),
    ('n4096-k1-tiny',        4096,  400,   1,     1,       0,  0,  40),
    ('n4096-k17-fast',       4096,  400,  17,   200,       0,  0,  40),
    ('n6000-k15-odd',        6000,  600,  15,    40,       0,  0,  40),
    ('n8000-k25-resid',      8000,  400,  25,    30,       0,  0,  40),
    ('n8192-k17-slow',       8192,  400,  17,    10,       0,  0,  40),
    ('n8192-k17-resid',      8192,  400,  17,    60,       0,  0,  40),
    ('n8192-k17-fast',       8192,  400,  17,   300,       0,  0,  40),
    ('n8192-k25-dense-all',  8192,  400,  25,  8192,       0,  0,  40),
    ('n8192-k17-m2000',      8192, 2000,  17,    60,       0,  0,  40),
    #   ★慢路扫到 u0 ≥ 4（`same=1` ⇒ 查询 = 整条点表上的均匀取样，自命中把命中铺到每个 512 块）
    ('n8192-k31-slowtail',   8192,  400,  31,    25,       0,  1,  40),
    ('n8192-k31-slowtail-ns',8192,  400,  31,    25,       0,  0,  40),
    #   ==== 必须一致退回的用例（臂入口闸 fail-closed ⇒ ok=0，输出仍须等于 golden）====
    ('fb-ign-same',          8192,  400,  17,    60,       1,  1,   0),
    ('fb-r0',                8192,  400,  17,     0,       0,  0,   0),
    ('fb-k33',               8192,  400,  33,    60,       0,  0,   0),
    ('fb-m1-tiny-part',      8192,    1,  17,    60,       0,  0,   0),
]


def radius_for(n, T):
    """在 [-1,1]^2 里取 r，使期望命中数 ≈ T（2D 圆盘 / 正方形面积 4）。"""
    if T <= 0:
        return 0.0
    return math.sqrt(4.0 * float(T) / (math.pi * float(n)))


def run(exe, n, m, k, r, ign, same, out):
    p = subprocess.run([exe, out, str(n), str(m), str(k), '%.9g' % r, str(ign), str(same)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('运行失败: %s n=%d m=%d k=%d' % (exe, n, m, k))
    return (p.stdout or '').strip().replace('\n', ' | ')


def read_i64(path):
    with io.open(path, 'rb') as f:
        b = f.read()
    return b, struct.unpack('<%dq' % (len(b) // 8), b)


def main():
    verbose = ('-v' in sys.argv)
    exe = {}
    print('== v2046-c6-brcb c6 专属 40 核门禁（A=标量 / B=本包 / PAR=v2045-csr-v4）==')
    exe['A'] = compose(K_NEW, False, 'A_' + PKG_NEW)
    exe['B'] = compose(K_NEW, True, 'B_' + PKG_NEW)
    exe['PAR'] = compose(K_PAR, True, 'PAR_' + PKG_PAR)

    fails = []
    tot_fast = tot_resid = tot_slow = 0
    for (name, n, m, k, T, ign, same, exp_ok) in CASES:
        r = radius_for(n, T)
        outs = {}
        lines = {}
        for col in ('A', 'B', 'PAR'):
            op = os.path.join(OUTD, '_o_%s_%s.bin' % (col, name))
            lines[col] = run(exe[col], n, m, k, r, ign, same, op)
            outs[col] = read_i64(op)
        ok = True
        why = []
        if outs['A'][0] != outs['B'][0]:
            ok = False; why.append('A!=B')
        if outs['A'][0] != outs['PAR'][0]:
            ok = False; why.append('A!=PAR')
        mism = 0
        if ok:
            av, bv = outs['A'][1], outs['B'][1]
            for i in range(len(av)):
                if av[i] != bv[i]:
                    mism += 1
        # 解析 B 列的 GATE 行
        g = {}
        for tok in lines['B'].split(' '):
            if '=' in tok:
                kk, vv = tok.split('=', 1)
                g[kk] = vv
        okn = int(g.get('ok', '-1'))
        nqsum = int(g.get('nqsum', '-1'))
        unw = g.get('unw', '-1/-1')
        fast = int(g.get('fast', '-1')); resid = int(g.get('resid', '-1')); slow = int(g.get('slow', '-1'))
        tot_fast += max(fast, 0); tot_resid += max(resid, 0); tot_slow += max(slow, 0)
        if okn != exp_ok:
            ok = False; why.append('ok=%d(期望 %d)' % (okn, exp_ok))
        if nqsum != m:
            ok = False; why.append('nqsum=%d!=m' % nqsum)
        if unw != '0/0':
            ok = False; why.append('unw=' + unw)
        if mism != 0:
            ok = False; why.append('mism=%d' % mism)
        if not ok:
            fails.append(name)
        print('  %-24s n=%-5d m=%-5d k=%-3d r=%-9.6f %s  A==B==PAR:%s  mism=%d  fast=%d resid=%d slow=%d  %s'
              % (name, n, m, k, r, 'ign' if ign else '   ', 'True' if ok else 'FALSE',
                 mism, fast, resid, slow, '' if ok else ('<<< ' + '; '.join(why))))
        if verbose:
            for col in ('A', 'B', 'PAR'):
                print('      %-3s %s' % (col, lines[col]))
    print('')
    print('== 三条路的总覆盖（全部用例累加，按查询计）==')
    print('   fast(512 档命中 >= k) = %d 条' % tot_fast)
    print('   residual(512 档不足、2048 档够) = %d 条' % tot_resid)
    print('   slow(慢路：分块扫 + 逐命中标量) = %d 条' % tot_slow)
    if fails:
        print('RESULT: FAIL  %d / %d 用例' % (len(fails), len(CASES)))
        for f in fails:
            print('   - ' + f)
        return 1
    print('RESULT: PASS  %d / %d 用例（A==B==PAR 逐字节、ok 计数、Σnq==m、unwritten==0，mismatches=0）'
          % (len(CASES), len(CASES)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
