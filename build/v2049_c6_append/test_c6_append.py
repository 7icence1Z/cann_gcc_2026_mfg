# =====================================================================
# [v2049-c6-append] c6 专属 `bn=40` 语义 + 阶梯插桩门禁（**新建**，不是常设套件）
#
#   为什么必须另建（AGENTS §4 ⑳ / §9 ⑳）：
#     ① `_suite_vec.py` 只跑 `bn=1`，而 `RadiusUbDirect` 的分区是 `bid/bn` 全局等分 ⇒
#        每核工作量/组数全由 `bn` 决定，`bn=1` 下**分组循环只跑 1 次**；
#     ② `RadiusUbDirect` 在 `k % 8 == 0`、`n < 512`、`ignSame` 三处立刻 return false
#        ⇒ 常设套件里 c6 形态基本进不了这条臂；
#     ③ 本包的唯一变量是"miss 的兜底从**从 0 重扫**改成**追加式 512 档阶梯**"，它的执行
#        路径完全由命中密度决定 ⇒ 必须**按密度铺用例**，并且**证明阶梯真的跑了、跑了几档**。
#
#   三列（同一份 DRV，只换内核文本）：
#     A   = v2049 内核、**不定义** `RADIUS_HAVE_VEC` ⇒ 出厂标量链
#     B   = v2049 内核、定义 `RADIUS_HAVE_VEC`、40 线程各一份假 UB ⇒ 本包
#     PAR = v2045-csr-v4 内核、同上（冻结父包）
#
#   判据（缺一不 PASS）：
#     ① `A == B == PAR` 逐字节（标量链 / 本包 / 父包三方）；
#     ② `GOLD`：numpy float32 逐位复算的题面语义（first-K 按 j 升序、不足补 `-1`）与 B 相同；
#     ③ 必须进臂的用例 40/40 核 `ok=1`；必须退回的 40/40 核 `ok=0` 且输出仍与 A 相同；
#     ④ `Σnq == m`（分区无缝无叠）、输出哨兵 `-999` 计数 `unw == 0/0`；
#     ⑤ **阶梯插桩**：本包每次进阶梯都是"每活跃查询每档 1 次 `CompareScalar` + 1 次
#        `GatherMask`" ⇒ 实测计数必须**恰好**等于
#            cmp  = Σ_groups ( ⌈gn/8⌉ + Φ_g )
#            gmsk = Σ_groups ( gn + Φ_g )
#        其中 Φ = Σ_rungs nMiss = Σ_queries R_i（`R_i` = 该查询需要的档数）。等式一成立就同时
#        证明了：阶梯按预测的档数执行、档内没有多余的活跃查询、满 kk 立刻摘除。
#
#   用法： python -X utf8 -B build/v2049_c6_append/test_c6_append.py [-v]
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

import numpy as np

PKG_NEW = 'v2049-c6-append'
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
            const int64_t src = (m > 0) ? ((i * n) / m) % n : 0;
            for (int64_t c = 0; c < dd; ++c) { fy[(size_t)(i * dd + c)] = fx[(size_t)(src * dd + c)]; }
        } else {
            for (int64_t c = 0; c < dd; ++c) { fy[(size_t)(i * dd + c)] = NextF(-1.0f, 1.0f); }
        }
    }

    // ---- 对齐：`a.x` 需 32 B、`a.o0/o1` 需 64 B（臂入口 fail-closed 闸）----
    std::vector<unsigned char> xbuf((size_t)(n * dd * 4) + 64);
    std::vector<unsigned char> ybuf((size_t)(m * dd * 4) + 64);
    unsigned char *xp = xbuf.data();
    unsigned char *yp = ybuf.data();
    while (((uintptr_t)xp & 63u) != 0u) { ++xp; }
    while (((uintptr_t)yp & 63u) != 0u) { ++yp; }
    std::memcpy(xp, fx.data(), (size_t)(n * dd * 4));
    std::memcpy(yp, fy.data(), (size_t)(m * dd * 4));

    // ---- 落 x/y 原样字节（宿主 numpy golden 用**内核看到的同一份位**，不走第二套生成器）----
    {
        char pb[4096];
        std::snprintf(pb, sizeof(pb), "%s.xy", outp);
        FILE *fh = std::fopen(pb, "wb");
        if (fh == NULL) { std::fprintf(stderr, "open xy fail\n"); return 3; }
        std::fwrite(xp, 1, (size_t)(n * dd * 4), fh);
        std::fwrite(yp, 1, (size_t)(m * dd * 4), fh);
        std::fclose(fh);
    }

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

    const int64_t qa = ((k & 7) == 0) ? 1 : (((k & 3) == 0) ? 2 : (((k & 1) == 0) ? 4 : 8));
    int64_t nqsum = 0, nempty = 0;
    for (int64_t t = 0; t < 40; ++t) {
        const int64_t q0 = PartQ0(m, 40, t, qa);
        const int64_t q1 = PartQ1(m, 40, t, qa);
        if (q1 > q0) { nqsum += q1 - q0; } else { ++nempty; }
    }

    // ---- 40 核（= 判题拓扑）----
    static const int NTH = 40;
    static const int NCNT = 9;
    long long cnt[NTH][NCNT];
    static const char *cn[NCNT] = {"cmp", "gmsk", "get", "set", "vec", "bar", "gmget",
                                   "cmplane", "gmsklane"};
    for (int t = 0; t < NTH; ++t) { for (int c = 0; c < NCNT; ++c) { cnt[t][c] = 0; } }
    int okv[NTH];
    for (int t = 0; t < NTH; ++t) { okv[t] = -1; }

#ifdef RADIUS_HAVE_VEC
    {
        std::vector<std::thread> th;
        th.reserve(NTH);
        for (int t = 0; t < NTH; ++t) {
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
                cnt[t][0] = g_n_cmp;   cnt[t][1] = g_n_gmsk; cnt[t][2] = g_n_get;
                cnt[t][3] = g_n_set;   cnt[t][4] = g_n_vec;  cnt[t][5] = g_n_bar;
                cnt[t][6] = g_n_get_gm;
                cnt[t][7] = g_n_cmplane; cnt[t][8] = g_n_gmsklane;
            });
        }
        for (size_t t = 0; t < th.size(); ++t) { th[t].join(); }
    }
    int nok = 0;
    for (int t = 0; t < NTH; ++t) { if (okv[t] == 1) { ++nok; } }
    long long tot[NCNT] = {0, 0, 0, 0, 0, 0, 0, 0, 0};
    for (int t = 0; t < NTH; ++t) { for (int c = 0; c < NCNT; ++c) { tot[c] += cnt[t][c]; } }
    int64_t unw0 = 0, unw1 = 0;
    for (int64_t t = 0; t < m * k; ++t) {
        if (o0p[(size_t)t] == -999) { ++unw0; }
        if (o1p[(size_t)t] == -999) { ++unw1; }
    }
    std::printf("GATE ok=%d/%d nqsum=%lld exp=%lld emptycore=%lld unw=%lld/%lld",
                nok, NTH, (long long)nqsum, (long long)m, (long long)nempty,
                (long long)unw0, (long long)unw1);
    for (int c = 0; c < NCNT; ++c) { std::printf(" %s=%lld", cn[c], tot[c]); }
    std::printf("\n");
#else
    {
        RadiusCoreArgs a2 = a;
        a2.bn = 1; a2.bid = 0; a2.q0 = 0; a2.q1 = m;
        RadiusRunRange<2, false>(a2);
    }
    long long tot[NCNT];
    tot[0] = g_n_cmp; tot[1] = g_n_gmsk; tot[2] = g_n_get; tot[3] = g_n_set;
    tot[4] = g_n_vec; tot[5] = g_n_bar;  tot[6] = g_n_get_gm;
    tot[7] = g_n_cmplane; tot[8] = g_n_gmsklane;
    int64_t unw0 = 0, unw1 = 0;
    for (int64_t t = 0; t < m * k; ++t) {
        if (o0p[(size_t)t] == -999) { ++unw0; }
        if (o1p[(size_t)t] == -999) { ++unw1; }
    }
    std::printf("GATE ok=0/%d nqsum=%lld exp=%lld emptycore=%lld unw=%lld/%lld",
                NTH, (long long)m, (long long)m, (long long)nempty,
                (long long)unw0, (long long)unw1);
    for (int c = 0; c < NCNT; ++c) { std::printf(" %s=%lld", cn[c], tot[c]); }
    std::printf("\n");
#endif
    FILE *fp = std::fopen(outp, "wb");
    if (fp == NULL) { std::fprintf(stderr, "open fail\n"); return 3; }
    std::fwrite(o0p, sizeof(int64_t), (size_t)(m * k * 2), fp);
    std::fclose(fp);
    return 0;
}
'''

#   `shim2dt.h` 只有 half↔float 的 `Cast`，本内核在 vec 段还用了 `Cast(float←int32)`。
CAST2 = r'''
namespace AscendC {
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {
    ++g_n_vec; (void)rm;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}
}
'''

#   `RadiusGlobalCSR`（别的臂，vec 段照样会被实例化）还要 `Sort32`/`MrgSort` ⇒ 搬
#   `build/v1932_sort32/shim_sort32.h` 里那份排序桩（`shim2dt.h` 本身没有排序模型）。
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
    #   只在该 TU 的**文本**上补两个"参与元素数"计数器（冻结的 shim2dt.h 一个字节不动）：
    #   `CompareScalar` / `GatherMask` 的价 ∝ calCount，调用次数不是价。
    for _old, _new in (
        ('static long long g_n_cmp  = 0;',
         'static long long g_n_cmp  = 0;\nstatic long long g_n_cmplane = 0;'
         '\nstatic long long g_n_gmsklane = 0;'),
        ('++g_n_vec; ++g_n_cmp;', '++g_n_vec; ++g_n_cmp; g_n_cmplane += (long long)calCount;'),
        ('(void)srcMode; ++g_n_vec; ++g_n_gmsk;',
         '(void)srcMode; ++g_n_vec; ++g_n_gmsk; g_n_gmsklane += (long long)calCount;'),
    ):
        if shim.count(_old) != 1:
            raise SystemExit('shim 插桩锚点命中 %d 次（要求 1）: %r' % (shim.count(_old), _old))
        shim = shim.replace(_old, _new)
    if vec:
        shim += CAST2 + SORT_STUB
        # 40 个线程各一份假 UB（192 KB × 40），否则 40 核共用一个数组 ⇒ 全是假读数。
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    core = ab.SIM.extract_core(kpath)
    parts = [
        '// 自动生成，勿手改（build/v2049_c6_append/test_c6_append.py）  %s  %s'
        % (os.path.basename(os.path.dirname(os.path.dirname(kpath))), tag),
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


#   name                     n     m      k   T(期望每查询命中数) ign same  期望ok 查 golden
CASES = [
    ('n6144-k10-T2',       6144, 16384, 10,     2,      0,  0,   40, 1),
    ('n6144-k10-T8',       6144, 16384, 10,     8,      0,  0,   40, 1),
    ('n6144-k15-T3',       6144, 16384, 15,     3,      0,  0,   40, 1),
    ('n6144-k15-T20',      6144, 16384, 15,    20,      0,  0,   40, 1),
    ('n6144-k20-T4',       6144, 16384, 20,     4,      0,  0,   40, 1),
    ('n6144-k20-T40',      6144, 16384, 20,    40,      0,  0,   40, 1),
    ('n6144-k31-T2',       6144, 16384, 31,     2,      0,  0,   40, 1),
    ('n6144-k31-T10',      6144, 16384, 31,    10,      0,  0,   40, 1),
    ('n6144-k31-dense',    6144, 16384, 31,  2000,      0,  0,   40, 1),
    ('n8192-k31-T4',       8192,  8192, 31,     4,      0,  0,   40, 1),
    ('n8192-k20-T6',       8192,  8192, 20,     6,      0,  0,   40, 1),
    #   ==== 阶梯边界：n 恰好 512（不跑阶梯）/ 1024 / alN 尾巴（rem64 = 448、384）====
    ('n512-k10-T1',         512,  4096, 10,     1,      0,  0,   40, 1),
    ('n1024-k10-T1',       1024,  4096, 10,     1,      0,  0,   40, 1),
    ('n3000-k15-T2',       3000,  4096, 15,     2,      0,  0,   40, 1),
    ('n7000-k31-T3',       7000,  4096, 31,     3,      0,  0,   40, 1),
    ('n6144-k31-T1-tight', 6144,  4096, 31,     1,      0,  0,   40, 1),
    #   ==== 必须一致退回的用例（臂入口闸 fail-closed ⇒ ok=0，输出仍须等于 A）====
    ('fb-ign-same',        6144,  4096, 15,     8,      1,  1,    0, 0),
    ('fb-k64',             6144,  4096, 64,     8,      0,  0,    0, 0),
    ('fb-k8-pad',          6144,  4096,  8,     8,      0,  0,    0, 0),
    ('fb-n256',             256,  4096, 15,     8,      0,  0,    0, 0),
    ('fb-r0',              6144,  4096, 15,     0,      0,  0,    0, 0),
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
    return struct.unpack('<%dq' % (len(b) // 8), b)


def golden_and_model(xy, n, m, k, rtext, verbose=False):
    """numpy float32 逐位复算（与内核同一运算次序、无 FMA）+ 阶梯档数模型。

    返回 (ok0[], ok1[], R[], h512[], cf)：
      ok0/ok1 = 期望的 `o0`/`o1`（int64，first-K 按 j 升序，不足补 -1）
      R       = 该查询需要的 512 档数（0 = 预扫就够，不进阶梯）
      h512    = [0,512) 内的命中数
      cf      = (cmp_mod, gmsk_mod, phi)  —— 按 bn=40 的组结构累加
    """
    r32 = np.float32(float(rtext))
    r2 = np.float32(r32 * r32)
    dd = 2
    xb = np.frombuffer(xy[0], dtype=np.float32, count=n * dd).reshape(n, dd)
    yb = np.frombuffer(xy[1], dtype=np.float32, count=m * dd).reshape(m, dd)
    alN = ((n + 511) // 512) * 512
    nb = alN // 512
    o0 = np.full((m, k), -1, dtype=np.int64)
    o1 = np.full((m, k), -1, dtype=np.int64)
    R = np.zeros(m, dtype=np.int32)
    h512 = np.zeros(m, dtype=np.int32)
    CH = 256
    for c0 in range(0, m, CH):
        c1 = min(m, c0 + CH)
        dx = xb[None, :, 0] - yb[c0:c1, 0:1]          # (c, n) float32
        dy = xb[None, :, 1] - yb[c0:c1, 1:2]
        d2 = dx * dx + dy * dy
        ms = (d2 <= r2)
        del dx, dy, d2
        h512[c0:c1] = ms[:, :512].sum(axis=1)
        # 每 512 块的命中数 → 累积 → 需要几档才能凑到 k
        pad = np.zeros((c1 - c0, alN - n), dtype=bool)
        msp = np.concatenate([ms, pad], axis=1) if alN > n else ms
        blk = msp.reshape(c1 - c0, nb, 512).sum(axis=2)          # (c, nb)
        need = k - h512[c0:c1]
        if nb > 1:
            cum = np.cumsum(blk[:, 1:], axis=1)                  # 档 1..nb-1
            reach = cum >= np.maximum(need, 1)[:, None]
            has = reach.any(axis=1)
            Ri = np.where(has, reach.argmax(axis=1) + 1, nb - 1)
            R[c0:c1] = np.where(need > 0, Ri, 0)
        for i in range(c1 - c0):
            idx = np.flatnonzero(ms[i])
            h = int(idx.size)
            if h > k:
                h = k
            if h > 0:
                o0[c0 + i, :h] = c0 + i
                o1[c0 + i, :h] = idx[:h]
        del ms, msp, blk
    # ---- 组结构模型（bn=40、GRP=16）----
    qa = 1 if (k % 8 == 0) else (2 if (k % 4 == 0) else (4 if (k % 2 == 0) else 8))
    kpad = ((k + 7) // 8) * 8
    cmp_mod = gmsk_mod = 0
    cmpl_mod = gmskl_mod = 0
    phi = 0
    for t in range(40):
        q0 = ((m * t // 40 + qa - 1) // qa) * qa
        q1 = ((m * (t + 1) // 40 + qa - 1) // qa) * qa
        if q1 > m:
            q1 = m
        nq = q1 - q0
        if nq <= 0:
            continue
        for gb in range(0, nq, 16):
            gn = min(16, nq - gb)
            s = int(R[q0 + gb:q0 + gb + gn].sum())
            phi += s
            cmp_mod += (gn + 7) // 8 + s
            #   预扫/阶梯：每个活跃查询各 1 次 `GatherMask`
            gmsk_mod += gn + s
            #   落盘压缩：`kpad != kk32`（本臂恒成立，入口闸 `k%8 != 0`）且 `gdma > 0`
            #   ⇒ 每组 2 次（`rowI` / `rowJ` 各一次，见 L3657 / L3685）
            if (((gn * k) >> 2) << 2) > 0:
                gmsk_mod += 2
            # ---- 参与元素数（真价 ∝ calCount，调用次数不是价）----
            nb_full = gn // 8
            tail = gn % 8
            cmpl_mod += nb_full * 4096 + (tail * 512 if tail else 0)
            gmskl_mod += gn * 512                        # 预扫：每查询 512 lane
            for i in range(gn):
                Ri = int(R[q0 + gb + i])
                for rr in range(1, Ri + 1):
                    rem = min(512, n - 512 * rr)
                    rem64 = ((rem + 63) >> 6) << 6
                    cmpl_mod += rem64                    # 阶梯：逐查询 `CompareScalar`
                    gmskl_mod += rem64                   # 阶梯：逐查询 `GatherMask`
            if (((gn * k) >> 2) << 2) > 0:
                gmskl_mod += 2 * gn * kpad               # 落盘压实
    return o0.reshape(-1), o1.reshape(-1), R, h512, (cmp_mod, gmsk_mod, phi,
                                                     cmpl_mod, gmskl_mod)


def rung_hist(R, k, h512):
    """`R_i` 直方图（"档命中计数"）——只统计真的要进阶梯的查询。"""
    act = R[h512 < k] if k > 0 else R
    if act.size == 0:
        return 'R=(no miss)'
    vals, cnts = np.unique(act, return_counts=True)
    parts = ['%d:%d' % (int(v), int(c)) for v, c in zip(vals, cnts)]
    return 'R={' + ' '.join(parts) + '}'


def main():
    verbose = ('-v' in sys.argv)
    exe = {}
    print('== v2049-c6-append c6 专属 40 核门禁（A=标量 / B=本包 / PAR=v2045-csr-v4）==')
    exe['A'] = compose(K_NEW, False, 'A_' + PKG_NEW)
    exe['B'] = compose(K_NEW, True, 'B_' + PKG_NEW)
    exe['PAR'] = compose(K_PAR, True, 'PAR_' + PKG_PAR)

    fails = []
    gsum = {'A': 0, 'B': 0, 'PAR': 0}
    csum = {'A': 0, 'B': 0, 'PAR': 0}
    lanetot = {'B': 0, 'PAR': 0}
    print('')
    print('  %-21s %5s %6s %3s %-4s | %-6s %-6s %-6s %5s | %6s %13s %13s | %-9s | %s'
          % ('case', 'n', 'm', 'k', 'densT', 'A==B', 'B==PAR', 'GOLD', 'ok', 'phi',
             'cmp B/模型', 'gmsk B/模型', 'lane B/PAR', 'R 档直方图'))
    for (name, n, m, k, T, ign, same, exp_ok, chk_gold) in CASES:
        r = radius_for(n, T)
        outs = {}
        lines = {}
        for col in ('A', 'B', 'PAR'):
            op = os.path.join(OUTD, '_o_%s_%s.bin' % (col, name))
            lines[col] = run(exe[col], n, m, k, r, ign, same, op)
            outs[col] = read_i64(op)
        why = []
        ab_eq = (outs['A'] == outs['B'])
        par_eq = (outs['A'] == outs['PAR'])
        if not ab_eq:
            why.append('A!=B')
        if not par_eq:
            why.append('A!=PAR')
        g = {}
        for tok in lines['B'].split(' '):
            if '=' in tok:
                kk, vv = tok.split('=', 1)
                g[kk] = vv
        gp = {}
        for tok in lines['PAR'].split(' '):
            if '=' in tok:
                kk, vv = tok.split('=', 1)
                gp[kk] = vv
        gp_c = int(gp.get('cmp', '-1'))
        gp_g = int(gp.get('gmsk', '-1'))
        okn = g.get('ok', '-1')
        nqsum = int(g.get('nqsum', '-1'))
        unw = g.get('unw', '-1/-1')
        if okn != '%d/40' % exp_ok:
            why.append('ok=%s(期望 %d/40)' % (okn, exp_ok))
        if nqsum != m:
            why.append('nqsum=%d!=m' % nqsum)
        if unw != '0/0':
            why.append('unw=' + unw)

        gold_txt = 'n/a '
        phi_s = '-'
        cmp_s = '-'
        gmsk_s = '-'
        bvp = '-'
        hist = '-'
        if chk_gold:
            with io.open(os.path.join(OUTD, '_o_B_%s.bin.xy' % name), 'rb') as f:
                xy = f.read()
            xr = xy[:n * 2 * 4]
            yr = xy[n * 2 * 4:]
            exp0, exp1, R, h512, (cmp_mod, gmsk_mod, phi, cmpl_mod, gmskl_mod) = \
                golden_and_model((xr, yr), n, m, k, '%.9g' % r, verbose)
            got0 = np.array(outs['B'][:m * k], dtype=np.int64)
            got1 = np.array(outs['B'][m * k:], dtype=np.int64)
            mism = int((got0 != exp0).sum() + (got1 != exp1).sum())
            gold_txt = 'OK' if mism == 0 else 'MISM%d' % mism
            if mism != 0:
                idx = np.flatnonzero((got0 != exp0) | (got1 != exp1))[:8]
                why.append('GOLD mism=%d first=%s' % (mism, idx.tolist()))
            phi_s = str(phi)
            hist = rung_hist(R, k, h512)
            if exp_ok == 40:
                mc = int(g.get('cmp', '-1'))
                mg = int(g.get('gmsk', '-1'))
                mcl = int(g.get('cmplane', '-1'))
                mgl = int(g.get('gmsklane', '-1'))
                pcl = int(gp.get('cmplane', '-1'))
                pgl = int(gp.get('gmsklane', '-1'))
                cmp_s = '%d/%d' % (mc, cmp_mod)
                gmsk_s = '%d/%d' % (mg, gmsk_mod)
                laneb = mcl + mgl
                lanep = pcl + pgl
                bvp = '%.3f' % (float(laneb) / float(lanep))
                if mc != cmp_mod:
                    why.append('cmp %d != %d' % (mc, cmp_mod))
                if mg != gmsk_mod:
                    why.append('gmsk %d != %d' % (mg, gmsk_mod))
                if mcl != cmpl_mod:
                    why.append('cmplane %d != %d' % (mcl, cmpl_mod))
                if mgl != gmskl_mod:
                    why.append('gmsklane %d != %d' % (mgl, gmskl_mod))
                if laneb > lanep:
                    why.append('掩码/压实参与元素数变多：%d > PAR %d' % (laneb, lanep))
                lanetot['B'] += laneb
                lanetot['PAR'] += lanep
        if exp_ok == 40:
            gsum['B'] += int(g.get('gmsk', 0))
            gsum['PAR'] += gp_g
            csum['B'] += int(g.get('cmp', 0))
            csum['PAR'] += gp_c
        print('  %-21s %5d %6d %3d %-4d | %-6s %-6s %-6s %5s | %6s %13s %13s | %-9s | %s'
              % (name, n, m, k, T, 'OK' if ab_eq else 'FAIL', 'OK' if par_eq else 'FAIL',
                 gold_txt, okn, phi_s, cmp_s, gmsk_s, bvp, hist))
        if why:
            fails.append((name, why))
            print('      <<< ' + '; '.join(why))
        if verbose:
            for col in ('A', 'B', 'PAR'):
                print('      %-3s %s' % (col, lines[col]))
    print('')
    if gsum['B'] > 0:
        print('== 进臂用例的向量算子总量（全部用例累加；**本机模拟计数，不是时间**）==')
        print('   调用次数：本包 B cmp = %d / gmsk = %d ；父包 PAR cmp = %d / gmsk = %d'
              % (csum['B'], gsum['B'], csum['PAR'], gsum['PAR']))
        print('   参与元素（真价 ∝ calCount）：本包 B = %d ；父包 PAR = %d ⇒ B/PAR = %.3f'
              % (lanetot['B'], lanetot['PAR'],
                 float(lanetot['B']) / float(lanetot['PAR'])))
    if fails:
        print('RESULT: FAIL  %d / %d 用例' % (len(fails), len(CASES)))
        for f, w in fails:
            print('   - %-21s %s' % (f, '; '.join(w)))
        return 1
    print('RESULT: PASS  %d / %d 用例（A==B==PAR 逐字节、GOLD 逐字节、ok 计数、Σnq==m、'
          'unwritten==0、cmp/gmsk == 阶梯档数模型）' % (len(CASES), len(CASES)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
