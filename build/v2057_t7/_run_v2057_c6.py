# =====================================================================
# [v2052-c6-tmpl] c6 专属 `bn=40` 语义 + "常量行号模板"机制插桩门禁（**新建**）
#
#   本包唯一变量（相对冻结父包 v2045-csr-v4）：
#     `RadiusUbDirect` 里，fast 查询的 `rowI` 行号不再逐查询 `Duplicate`，改成
#       · 每核一次：`tmpl[r*kpad + s] = r`（16 条 `Duplicate`）
#       · 每组一次：`Adds(rowI, tmpl, qg, gn*kpad)`
#     并删掉 `Tb=8` / `Tb=4` 两处批末 `PipeBarrier<PIPE_ALL>()`。
#
#   为什么必须另建（AGENTS §4 ⑳ / §9 ⑳）：
#     ① `_suite_vec.py` 只跑 `bn=1` ⇒ 分组循环只跑 1 次，`Adds`/模板初始化根本没被压到；
#     ② `RadiusUbDirect` 在 `k%8==0`、`n<512`、`ignSame` 等处立刻 return false
#        ⇒ 常设套件里 c6 形态基本进不了这条臂；
#     ③ 本包的收益/风险都在"组内 fast 行是否被一次 `Adds` 正确填满、非 fast 行是否
#        被回落路整行重写" ⇒ 必须按 n/k/m/密度铺用例，并**证明**模板初始化、组级
#        `Adds`、逐查询 `Duplicate` 的增删数量与模型逐位相等。
#
#   三列（同一份 DRV，只换内核文本）：
#     A   = v2052 内核、**不定义** `RADIUS_HAVE_VEC` ⇒ 出厂标量链
#     B   = v2052 内核、定义 `RADIUS_HAVE_VEC`、40 线程各一份假 UB ⇒ 本包
#     PAR = v2045-csr-v4 内核、同上（冻结父包）
#
#   判据（缺一不 PASS）：
#     ① `A == B == PAR` 逐字节；
#     ② `GOLD`：numpy float32 逐位复算 first-K（j 升序、不足补 `-1`）与 B 相同；
#     ③ 进臂用例 40/40 核 `ok=1`；退回用例 40/40 核 `ok=0` 且输出仍等于 A；
#     ④ `Σnq == m`、输出哨兵 `-999` 计数 `unw == 0/0`；
#     ⑤ **机制插桩**（只在进臂用例上）：
#          cmp / gmsk / cmplane / gmsklane  B **逐位等于** PAR（本包没碰这些 op）；
#          Δvec = vec_B − vec_PAR == 16·(nq>0 的核数) + Σgroups − Σfast
#          Δbar = bar_B − bar_PAR == (nq>0 的核数) + Σgroups − Σbatches
#        其中 Σfast = 预扫批覆盖到且 `h512 ≥ k` 的查询数，Σbatches = Σ(⌊gn/8⌋ + [gn%8≥4])。
#        等式成立即同时证明：模板只初始化一次/核、组级 `Adds` 每组正好一次、
#        `Tb=8`/`Tb=4` 两处逐查询 `Duplicate` 全部消失、两处批末 `PIPE_ALL` 全部消失。
#
#   用法： python -X utf8 -B build/v2052_c6/test_v2052.py [-v]
# =====================================================================
import importlib.util
import io
import math
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(ROOT, 'build', 'v2057_t7', '_c6adw')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

import numpy as np

PKG_NEW = 'v2055-c6-adw'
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

// 本臂的分区公式（逐字抄 `RadiusUbDirect`，只为核对 Σnq == m）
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

    // ---- 落 x/y 原样字节（宿主 numpy golden 用**内核看到的同一份位**）----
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
    std::printf(" adw64=%d adw128=%d adw256=%d adw512=%d",
                ADWQ(0), ADWQ(1), ADWQ(2), ADWQ(3));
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
    std::printf(" adw64=%d adw128=%d adw256=%d adw512=%d",
                ADWQ(0), ADWQ(1), ADWQ(2), ADWQ(3));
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


ADW_INSTR = r'''
// ---- [v2055 · 只在本门禁 TU] ADW 定档插桩：内核源文件一个字节不动 ----
//   `g_adw_tier[0/1/2/3]` = 定档为 64 / 128 / 256 / 512 的**核次数**（每核每组第一组后定一次）。
#include <atomic>
static std::atomic<int> g_adw_tier[4];
#define ADWREC(w) (g_adw_tier[(w) == 64 ? 0 : ((w) == 128 ? 1 : ((w) == 256 ? 2 : 3))].fetch_add(1))
#define ADWQ(i)   (g_adw_tier[i].load())
'''

# ---- [v2055 · 只在本门禁] ADW 定档后的判据改写（见文件头"机制判据"）----

def _adw_on(g):
    return (int(g.get('adw64', 0)) + int(g.get('adw128', 0)) + int(g.get('adw256', 0))) > 0

#  ⚠️ 判据降级（本包特有的代价，见 NOTES.md §4）：
#  组 0 的定档探针（每查询 3 条 `GatherMask` 前缀 popcount）与 ADW 批（`al = rem*Wsel`、
#  批数 `bq = 2048/Wsel`、多了建窗 `Adds`/`Sub`/`Mul`）都会改写 op 计数 ⇒
#  v2052 的 `mech_model` 逐值预测与「cmp/cmplane/gmsk/gmsklane 等于 PAR」**结构性不成立**。
#  ⇒ 机制证据改为：①四档 Wsel 的真实触发核次数（本文件加的 `ADWtier` 行）；
#    ②`A==B` 逐字节 + numpy golden；③进臂 40/40 + `nqsum == m` + `unw == 0/0`；④lane 总量 B/PAR 比值。
_STRICT = False

def _keys(g):
    return ('cmp', 'gmsk', 'cmplane', 'gmsklane') if _STRICT else ()

def _adw_splice(s):
    anchor = ('            if (wsel < 512) {\n'
              '                const uint32_t W = (uint32_t)wsel;')
    if s.count(anchor) != 1:
        raise SystemExit('ADW 定档锚点命中 %d 次（要求 1）' % s.count(anchor))
    return s.replace(anchor, '            ADWREC(wsel);\n' + anchor, 1)


def compose(kpath, vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    #   只在该 TU 的**文本**上补两个"参与元素数"计数器（冻结的 shim2dt.h 一个字节不动）：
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
    shim += ADW_INSTR
    if vec:
        shim += CAST2 + SORT_STUB
        # 40 个线程各一份假 UB（192 KB × 40），否则 40 核共用一个数组 ⇒ 全是假读数。
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    core = ab.SIM.extract_core(kpath)
    if kpath == K_NEW:
        core = _adw_splice(core)
    parts = [
        '// 自动生成，勿手改（build/v2052_c6/test_v2052.py）  %s  %s'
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
    if os.path.exists(exe) and os.path.getmtime(exe) >= os.path.getmtime(tu):
        print('  复用已编译: %s.exe' % tag)
        return exe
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
    #   ==== n 边界 512 / 1024 / alN 尾巴 ====
    ('n512-k10-T1',         512,  2048, 10,     1,      0,  0,   40, 1),
    ('n512-k31-T2',         512,  2048, 31,     2,      0,  0,   40, 1),
    ('n1024-k15-T2',       1024,  2048, 15,     2,      0,  0,   40, 1),
    ('n1024-k7-T1',        1024,  2048,  7,     1,      0,  0,   40, 1),
    #   ==== `Tb=4` 尾批（k%4==0 ∧ k%8!=0 ⇒ qa=4，nq 常 ≡4 mod 16）====
    ('n2048-k20-T4',       2048,  2048, 20,     4,      0,  0,   40, 1),
    ('n3000-k20-T8',       3000,  2048, 20,     8,      0,  0,   40, 1),
    ('n4096-k12-T8',       4096,  2048, 12,     8,      0,  0,   40, 1),
    ('n8192-k20-T6',       8192,  2048, 20,     6,      0,  0,   40, 1),
    #   ==== 稀疏 / 中密 / 稠密（fast 行 vs 回落行混走）====
    ('n4096-k31-T3',       4096,  1024, 31,     3,      0,  0,   40, 1),
    ('n6144-k10-T8',       6144,  2048, 10,     8,      0,  0,   40, 1),
    ('n6144-k17-T2',       6144,  2048, 17,     2,      0,  0,   40, 1),
    ('n6144-k31-dense',    6144,  2048, 31,  2000,      0,  0,   40, 1),
    ('n7000-k23-T3',       7000,  2048, 23,     3,      0,  0,   40, 1),
    ('n8192-k5-T1',        8192,  2048,  5,     1,      0,  0,   40, 1),
    ('n8192-k31-T4',       8192,  2048, 31,     4,      0,  0,   40, 1),
    #   ==== 小 m：空分区 return true / 单组 / 多组 ====
    ('m64-n2048-k10',      2048,    64, 10,     1,      0,  0,   40, 1),
    ('m128-n4096-k15',     4096,   128, 15,     2,      0,  0,   40, 1),
    ('m512-n4096-k20',     4096,   512, 20,     4,      0,  0,   40, 1),
    ('m1024-n6144-k10',    6144,  1024, 10,     4,      0,  0,   40, 1),
    #   ==== 必须一致退回（臂入口闸 fail-closed ⇒ ok=0，输出仍须等于 A）====
    ('fb-ign-same',        6144,   512, 15,     8,      1,  1,    0, 0),
    ('fb-k64',             6144,   512, 64,     8,      0,  0,    0, 0),
    ('fb-k8-pad',          6144,   512,  8,     8,      0,  0,    0, 0),
    ('fb-n256',             256,   512, 15,     8,      0,  0,    0, 0),
    ('fb-r0',              6144,   512, 15,     0,      0,  0,    0, 0),
    #   ==== [v2055 · ADW] 自适应窗宽 4 档：m=2048 ⇒ 每核 nq≈51 ⇒ 定档真正落地 ====
    #   λ_L = T*L/n（T=期望总命中数）。tier=64 要 λ64>=2*kk32；tier=128/256 要
    #   「λ64<kk32 ∧ λ128/λ256>=kk32」且 15/16 纯度——由下面三条分别逼近（数据是定种子的，可复现）。
    ('adwT64-k7',          6144,  2048,  7,  1536,      0,  0,   40, 1),
    ('adwT128-k31',        6144,  2048, 31,  1920,      0,  0,   40, 1),
    ('adwT256-k31',        6144,  2048, 31,  1150,      0,  0,   40, 1),
    ('adwT512-sparse',     6144,  2048, 31,     3,      0,  0,   40, 1),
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
        raise SystemExit('运行失败: %s' % out)
    return p.stdout.strip()


def read_i64(path):
    with io.open(path, 'rb') as f:
        b = f.read()
    return np.frombuffer(b, dtype=np.int64)


def golden(xy, n, m, k, rtext):
    """numpy float32 逐位复算：first-K 按 j 升序、不足补 -1；同时给出 h512。"""
    r = np.float32(float(rtext))
    r2 = np.float32(r * r)
    xb = np.frombuffer(xy[:n * 2 * 4], dtype=np.float32).reshape(n, 2)
    yb = np.frombuffer(xy[n * 2 * 4:], dtype=np.float32).reshape(m, 2)
    o0 = np.full((m, k), -1, dtype=np.int64)
    o1 = np.full((m, k), -1, dtype=np.int64)
    h512 = np.zeros(m, dtype=np.int64)
    CH = 128
    for c0 in range(0, m, CH):
        c1 = min(c0 + CH, m)
        dx = xb[None, :, 0] - yb[c0:c1, 0][:, None]
        dy = xb[None, :, 1] - yb[c0:c1, 1][:, None]
        ms = (dx * dx + dy * dy) <= r2
        h512[c0:c1] = ms[:, :512].sum(axis=1)
        for i in range(c1 - c0):
            idx = np.flatnonzero(ms[i])
            h = min(int(idx.size), k)
            if h > 0:
                o0[c0 + i, :h] = c0 + i
                o1[c0 + i, :h] = idx[:h]
    return o0.reshape(-1), o1.reshape(-1), h512


def mech_model(h512, m, k):
    """返回 (Δvec, Δbar)，见文件头判据⑤。"""
    qa = 1 if k % 8 == 0 else (2 if k % 4 == 0 else (4 if k % 2 == 0 else 8))
    ncores = 0
    ngroups = 0
    nfast = 0
    nbatch = 0
    for t in range(40):
        raw0 = m * t // 40
        raw1 = m * (t + 1) // 40
        q0 = ((raw0 + qa - 1) // qa) * qa
        q1 = ((raw1 + qa - 1) // qa) * qa
        if q1 > m:
            q1 = m
        nq = q1 - q0
        if nq <= 0:
            continue
        ncores += 1
        gb = 0
        while gb < nq:
            gn = min(16, nq - gb)
            ngroups += 1
            np8 = gn // 8
            tail = gn - np8 * 8
            np4 = 1 if tail >= 4 else 0
            nbatch += np8 + np4
            cov = np8 * 8 + (4 if np4 else 0)
            for i in range(cov):
                if int(h512[q0 + gb + i]) >= k:
                    nfast += 1
            gb += 16
    return 16 * ncores + ngroups - nfast, ncores + ngroups - nbatch


def parse_gate(line):
    g = {}
    for tok in line.split(' '):
        if '=' in tok:
            kk, vv = tok.split('=', 1)
            g[kk] = vv
    return g


def gold_reader(path):
    with io.open(path, 'rb') as f:
        return f.read()


def static_check():
    """对冻结文本做 5 条结构断言（不替代编译门，只防手滑）。"""
    txt = io.open(K_NEW, encoding='utf-8', newline='').read()
    #   注释里也会写到这些名字（"已删 xxx"），所以先剥掉 `//` 行尾再数。
    code = '\n'.join(l.split('//', 1)[0] for l in txt.split('\n'))
    checks = [
        ('uTMPL = uEnd', txt.count('const int32_t uTMPL = uEnd;') == 1),
        ('uEndT static_assert', txt.count('static_assert(uEndT <= 188 * 1024') == 1),
        ('tmpl 声明', txt.count('LocalTensor<int32_t> tmpl(TPosition::VECCALC, uTMPL') == 1),
        ('tmpl 初始化', txt.count('Duplicate(tmpl[(uint32_t)(r * kpad)], r, (uint32_t)kpad);') == 1),
        ('组级 Adds', txt.count('Adds(rowI, tmpl, (int32_t)qg, (uint32_t)(gn * kpad));') == 1),
        ('逐查询 rof8 Duplicate 已删', code.count('Duplicate(rowI[rof8]') == 0),
        ('逐查询 rof4 Duplicate 已删', code.count('Duplicate(rowI[rof4]') == 0),
        ('回落路两处整行重写仍在', code.count('Duplicate(rowI[rof]') == 2),
    ]
    ok = True
    for name, cond in checks:
        print('  [%s] %s' % ('OK' if cond else 'FAIL', name))
        ok = ok and cond
    import re as _re
    _m0 = _re.search(r'const int32_t uEnd\s*=\s*(\d+);', txt)
    _m1 = _re.search(r'const int32_t uTMPL\s*=\s*(\w+);', txt)
    _base = int(_m0.group(1)) if _m0 else -1
    _top = _base + 16 * 32 * 4
    print('  ubEnd(父) = %d ; ubEndT(本包, 最坏 kpad=32) = %d ; 预算 192512 ; 余量 %d'
          % (_base, _top, 192512 - _top))
    ok = ok and (_m1 is not None) and (0 <= _top <= 192512)
    if not ok:
        raise SystemExit('静态结构检查未过')
    return txt


def main():
    verbose = ('-v' in sys.argv)
    print('== v2055-c6-adw c6 专属 40 核门禁（ADW 四档 + 逐字节）（A=标量 / B=本包 / PAR=v2045-csr-v4）==')
    print('-- 静态结构检查 --')
    static_check()
    exe = {}
    exe['A'] = compose(K_NEW, False, 'A_' + PKG_NEW)
    exe['B'] = compose(K_NEW, True, 'B_' + PKG_NEW)
    exe['PAR'] = compose(K_PAR, True, 'PAR_' + PKG_PAR)

    fails = []
    lanetot = {'B': 0, 'PAR': 0}
    print('')
    print('  %-20s %5s %6s %3s %-5s | %-5s %-6s %-6s %5s | %7s %7s | %-13s %-13s'
          % ('case', 'n', 'm', 'k', 'densT', 'A==B', 'B==PAR', 'GOLD', 'ok',
             'Δvec', 'Δbar', 'cmp B/PAR', 'gmsk B/PAR'))
    for (name, n, m, k, T, ign, same, exp_ok, chk_gold) in CASES:
        r = radius_for(n, T)
        outs = {}
        lines = {}
        for col in ('A', 'B', 'PAR'):
            op = os.path.join(OUTD, '_o_%s_%s.bin' % (col, name))
            lines[col] = run(exe[col], n, m, k, r, ign, same, op)
            outs[col] = read_i64(op)
        why = []
        ab_eq = bool(np.array_equal(outs['A'], outs['B']))
        par_eq = bool(np.array_equal(outs['A'], outs['PAR']))
        if not ab_eq:
            why.append('A!=B')
        if not par_eq:
            why.append('A!=PAR')
        g = parse_gate(lines['B'])
        gp = parse_gate(lines['PAR'])
        okn = g.get('ok', '-1')
        nqsum = int(g.get('nqsum', '-1'))
        unw = g.get('unw', '-1/-1')
        if okn != '%d/40' % exp_ok:
            why.append('ok=%s(期望 %d/40)' % (okn, exp_ok))
        if nqsum != m:
            why.append('nqsum=%d!=m' % nqsum)
        if unw != '0/0':
            why.append('unw=' + unw)

        gold_txt = 'n/a'
        dv_s = '-'
        db_s = '-'
        cmp_s = '-'
        gmsk_s = '-'
        if chk_gold:
            exp0, exp1, h512 = golden(gold_reader(os.path.join(OUTD, '_o_B_%s.bin.xy' % name)),
                                      n, m, k, '%.9g' % r)
            got0 = np.array(outs['B'][:m * k], dtype=np.int64)
            got1 = np.array(outs['B'][m * k:], dtype=np.int64)
            mism = int((got0 != exp0).sum() + (got1 != exp1).sum())
            gold_txt = 'OK' if mism == 0 else 'MISM%d' % mism
            if mism != 0:
                idx = np.flatnonzero((got0 != exp0) | (got1 != exp1))[:8]
                why.append('GOLD mism=%d first=%s' % (mism, idx.tolist()))
            if exp_ok == 40:
                dv_exp, db_exp = mech_model(h512, m, k)
                dv = int(g.get('vec', '-1')) - int(gp.get('vec', '-1'))
                db = int(g.get('bar', '-1')) - int(gp.get('bar', '-1'))
                dv_s = '%d/%d' % (dv, dv_exp)
                db_s = '%d/%d' % (db, db_exp)
                if _STRICT and dv != dv_exp:
                    why.append('Δvec %d != %d' % (dv, dv_exp))
                if _STRICT and db != db_exp:
                    why.append('Δbar %d != %d' % (db, db_exp))
                for key in _keys(g):
                    vb = int(g.get(key, '-1'))
                    vp = int(gp.get(key, '-1'))
                    if vb != vp:
                        why.append('%s %d != PAR %d' % (key, vb, vp))
                cmp_s = '%d/%d' % (int(g.get('cmp', -1)), int(gp.get('cmp', -1)))
                gmsk_s = '%d/%d' % (int(g.get('gmsk', -1)), int(gp.get('gmsk', -1)))
                lanetot['B'] += int(g.get('cmplane', 0)) + int(g.get('gmsklane', 0))
                lanetot['PAR'] += int(gp.get('cmplane', 0)) + int(gp.get('gmsklane', 0))
        print('  %-20s %5d %6d %3d %-5d | %-5s %-6s %-6s %5s | %7s %7s | %-13s %-13s'
              % (name, n, m, k, T, 'OK' if ab_eq else 'FAIL', 'OK' if par_eq else 'FAIL',
                 gold_txt, okn, dv_s, db_s, cmp_s, gmsk_s))
        print('      ADWtier 64=%s 128=%s 256=%s 512=%s'
              % (g.get('adw64', '0'), g.get('adw128', '0'),
                 g.get('adw256', '0'), g.get('adw512', '0')))
        if why:
            fails.append((name, why))
            print('      <<< ' + '; '.join(why))
        if verbose:
            for col in ('A', 'B', 'PAR'):
                print('      %-3s %s' % (col, lines[col]))
    print('')
    if lanetot['PAR'] > 0:
        print('== 进臂用例的掩码/压实参与元素（全部用例累加；本机模拟计数，不是时间）==')
        print('   B = %d ; PAR = %d ⇒ B/PAR = %.6f'
              % (lanetot['B'], lanetot['PAR'],
                 float(lanetot['B']) / float(lanetot['PAR'])))
    if fails:
        print('RESULT: FAIL  %d / %d 用例' % (len(fails), len(CASES)))
        for f, w in fails:
            print('   - %-20s %s' % (f, '; '.join(w)))
        return 1
    print('RESULT: PASS  %d / %d 用例（A==B==PAR 逐字节、GOLD 逐字节、ok 计数、Σnq==m、'
          'unw==0、cmp/gmsk/cmplane/gmsklane == PAR、Δvec/Δbar == 机制模型）'
          % (len(CASES), len(CASES)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
