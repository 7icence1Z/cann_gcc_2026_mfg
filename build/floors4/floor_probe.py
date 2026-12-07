# -*- coding: utf-8 -*-
"""build/floors4/floor_probe.py —— 四个 µs 格的 prep **逐 op 计数**（不发炮、不改任何包、不改冻结脚本）。

要解决的问题
------------
`AGENTS.md` §0.1 只有一个地板数：`t0(20) + prep = 5.090 + 1.381 = 6.471 µs`，而且 `5.090` 只量过 **c1**
（`v623-entryfloor` 的 cells 2–8 全 `Skipped`）⇒ **c2/c7/c8 的地板从来没量过**。
本脚本用本地 fixture 把 `prep` 按格拆开（不花任何判题额度）。

怎么做的（全部在内存里改文本，不落盘到 `ops/` 或冻结的 `build/`）
------------------------------------------------------------
1. **相位闸** `g_ph`：进入 `RadiusSmallDirect` / `RadiusGridScan` 置 1（prep 窗口开始），
   进入第一条 **查询** 循环（薄路径批循环 L2709 / 厚路径查询循环 L1018）置 0（prep 窗口结束）
   ⇒ 同一套 shim 计数器按 `prep / body` 两桶分开累计。
2. **逐 op 计数**：shim 的每个原语 `++g_pc[phase][k]`（16 个家族，见 `NAMES`），
   另记 `DataCopy(GM->UB)` 的元素数、造表倍长轮数（`sp <<= 1` 三个循环）。
3. **复刻判题入口**：原驱动直接调 `RadiusRunRange`，**绕过 `radius()` L6310–6394 的薄路径**。
   本脚本在驱动里插一个 `PH_ENTRY<DD,FP16>`，逐字复刻 `fastOK` + `kAli/qa` + `RadiusSmallDirect`，
   失败才回落 `RadiusRunRange`；`thin_try/thin_hit` 报告每格**实际**走哪条路。
4. **x/y 32 B 对齐**：真机 GM 基址恒对齐；本地 `std::vector` 不保证 ⇒ 拷贝到对齐缓冲，
   否则 `fastOK` 的 `(x & 31) == 0` 会假失败、µs 格全部静默掉进厚路径（读数全废）。

判据
----
`cmp_gold` 逐字节 `diff==0`（语义没被插桩改坏）；`thin_hit == bn_nextry` 才说明薄路径真跑了。

用法
----
    python -X utf8 -B build/floors4/floor_probe.py            # 全表
    python -X utf8 -B build/floors4/floor_probe.py c1         # 只跑 label 里含 c1 的格
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

PKG = 'v2571-yub'
BN_JUDGE = {'c1': 12, 'c7': 12, 'c2': 19, 'c8': 19}   # 见 REPORT.md §2 的 cap 推导
MYD = os.path.join(ROOT, 'build', 'floors4', '_out')
os.makedirs(MYD, exist_ok=True)
ab.CASE = os.path.join(MYD, '_case_%d.txt' % os.getpid())   # 不用共享的 build/v2202_suite/_out

# ---------------------------------------------------------------------------
# 0) 计数器家族（下标即 g_pc 的第二维）
# ---------------------------------------------------------------------------
NAMES = ['vec', 'bar', 'dcm', 'dcc', 'get', 'set', 'getgm', 'gath',
         'gmsk', 'cmp', 'cvi', 'dup', 'flag', 'cast', 'adds', 'wrm']
PRICE = {  # cycle/次（见 REPORT.md §4；`AGENTS.md` §0.7 第 5 条 + `v836`）
    'vec': 73.0, 'bar': 24.0, 'get': 7.4, 'set': 7.4, 'getgm': 73.0,
    'gath': 73.0, 'flag': 24.0, 'cast': 73.0, 'wrm': 73.0,
    'dcc': 73.0,           # 一条 GM->UB DMA 的头
    'dcm': 0.0,            # 元素数不计（与算术重叠，见 REPORT.md §4 反证）
}
CLK_GHZ = 1.365

DECL2 = RS.DECL + (
    '// ---- [floors4] prep 相位计数（只在本地桩里；真机上不存在）----\n'
    'static int g_ph = 0;                       // 1 = prep 窗口（进函数 -> 第一条查询循环）\n'
    'static long long g_pc[2][16] = {{0}};      // [phase][family]\n'
    'static long long g_ph_hits = 0;            // prep 窗口打开次数（= 调用了几次扫描函数）\n'
    'static long long g_ph_rounds[2] = {0, 0};  // 造表倍长轮数（prep / body）\n'
    'static long long g_thin_try = 0;           // 驱动入口复刻：尝试薄路径的核数\n'
    'static long long g_thin_hit = 0;           // 其中 RadiusSmallDirect 兑现的核数\n'
    'static long long g_dbg[8] = {0};           // 定位用：prep 窗口内的分段快照\n'
    '#define PH_ADD(k) do { ++g_pc[(g_ph) ? 1 : 0][(k)]; } while (0)\n'
    '#define PH_ELEM(k, v) do { g_pc[(g_ph) ? 1 : 0][(k)] += (long long)(v); } while (0)\n'
)

DUMP2 = RS.DUMP + (
    '\nnamespace { struct VFloor4Dump { ~VFloor4Dump() {\n'
    '    for (int ph = 0; ph < 2; ++ph) {\n'
    '        fprintf(stderr, "PH %s", ph ? "prep" : "body");\n'
    '        for (int k = 0; k < 16; ++k) { fprintf(stderr, " %lld", g_pc[ph][k]); }\n'
    '        fprintf(stderr, "\\n");\n'
    '    }\n'
    '    fprintf(stderr, "PHX phhits=%lld rounds_prep=%lld rounds_body=%lld thin_try=%lld thin_hit=%lld\\n",\n'
    '        g_ph_hits, g_ph_rounds[1], g_ph_rounds[0], g_thin_try, g_thin_hit);\n'
    '    fprintf(stderr, "PHD dPostDeint=%lld dPreBatch=%lld setPostDeint=%lld setPreBatch=%lld base=%lld\\n",\n'
    '        g_dbg[1], g_dbg[2], g_dbg[3], g_dbg[4], g_dbg[5]);\n'
    '} } g_floor4_dump; }\n'
)

# ---------------------------------------------------------------------------
# 1) shim 插桩（内存里改 SHIMBASE 文本；锚点必须唯一，命中数写死断言）
# ---------------------------------------------------------------------------
GLOBAL_PATCH = [
    ('++g_n_vec;',    '++g_n_vec; PH_ADD(0);'),
    ('++g_n_bar;',    '++g_n_bar; PH_ADD(1);'),
    ('++g_n_get;',    '++g_n_get; PH_ADD(4);'),
    ('++g_n_set;',    '++g_n_set; PH_ADD(5);'),
    ('++g_n_get_gm;', '++g_n_get_gm; PH_ADD(6);'),
    ('++g_n_gath;',   '++g_n_gath; PH_ADD(7);'),
    ('++g_n_gmsk;',   '++g_n_gmsk; PH_ADD(8);'),
    ('++g_n_cmp;',    '++g_n_cmp; PH_ADD(9);'),
    ('++g_n_cvi;',    '++g_n_cvi; PH_ADD(10);'),
    ('++g_n_sf;',     '++g_n_sf; PH_ADD(12);'),
    ('++g_n_wait;',   '++g_n_wait; PH_ADD(12);'),
]
SHIM_PATCH = [
    # DataCopy(GM->UB)：调用次数 + 元素数
    ('    ++g_n_dcc; ++g_n_dc;\n    g_n_dc += (long long)count - 1;',
     '    ++g_n_dcc; ++g_n_dc; PH_ADD(3); PH_ELEM(2, (long long)count);\n'
     '    g_n_dc += (long long)count - 1;', 1),
    # DataCopyPad(GM->UB)：点/y 的跨步 DMA
    ('    (void)pp;\n    ++g_n_dc;',
     '    (void)pp;\n    ++g_n_dc; PH_ADD(3);'
     ' PH_ELEM(2, (long long)p.blockLen / (long long)sizeof(T));', 1),
    ('inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;',
     'inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec; PH_ADD(11);', 1),
    ('inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     'inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) '
     '{ ++g_n_vec; PH_ADD(14);', 1),
    # Cast 在 shim 里**没有** g_n_vec ⇒ 单独计（fp16 的 prep 全靠它）
    ('inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {',
     'inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) '
     '{ PH_ADD(13);', 1),
    ('inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {',
     'inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) '
     '{ PH_ADD(13);', 1),
    ('    ++g_wrm_inv[1];', '    ++g_wrm_inv[1]; PH_ADD(15);', 1),
    ('    ++g_wrm_inv[0];', '    ++g_wrm_inv[0]; PH_ADD(15);', 1),
]

# ---------------------------------------------------------------------------
# 2) kernel 插桩（CORE 段文本；相位闸 + 造表轮数）
# ---------------------------------------------------------------------------
CORE_PATCH = [
    # 薄路径入口
    ('__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
     '                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1,\n'
     '                                         bool entryFull = false) {',
     '__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
     '                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1,\n'
     '                                         bool entryFull = false) {\n'
     '    g_ph = 1; ++g_ph_hits; g_dbg[5] = g_pc[1][4]; g_dbg[6] = g_pc[1][5];', 1),
    # 厚路径入口
    ('__aicore__ __attribute__((noinline)) bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
     '                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {',
     '__aicore__ __attribute__((noinline)) bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
     '                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n'
     '    g_ph = 1; ++g_ph_hits; g_dbg[5] = g_pc[1][4]; g_dbg[6] = g_pc[1][5];', 1),
    # 薄路径第一条批循环（prep 结束）
    ('    for (int64_t q0 = qcur; q0 < qseg; q0 += (int64_t)Tb) {',
     '    for (int64_t q0 = qcur; q0 < qseg; q0 += (int64_t)Tb) {\n'
     '        g_dbg[2] = g_pc[1][4] - g_dbg[5]; g_dbg[4] = g_pc[1][5] - g_dbg[6];\n'
     '        g_ph = 0;', 1),
    # 薄路径：解交错之后（分段快照）
    ('    const int32_t kk8i = (int32_t)kk8;   // [v1963] 所有向量 op 的长度 = kk8（父包 = kk）',
     '    g_dbg[1] = g_pc[1][4] - g_dbg[5]; g_dbg[3] = g_pc[1][5] - g_dbg[6];\n'
     '    const int32_t kk8i = (int32_t)kk8;   // [v1963] 所有向量 op 的长度 = kk8（父包 = kk）', 1),
    # 厚路径第一条查询循环（prep 结束）
    ('        for (int64_t q = 0; q < nq; ++q) {\n            if (!ybulk) {',
     '        for (int64_t q = 0; q < nq; ++q) { g_ph = 0;\n            if (!ybulk) {', 1),
    # 造表倍长轮数：厚路径 L953 / L1438（ntab）
    ('sp < ntab; sp <<= 1) {', 'sp < ntab; sp <<= 1) { ++g_ph_rounds[g_ph];', 2),
    # 造表倍长轮数：薄路径 L2570（nvu）
    ('sp < nvu; sp <<= 1) {', 'sp < nvu; sp <<= 1) { ++g_ph_rounds[g_ph];', 1),
    # ⚠️ kernel 自己补的两条 `#if defined(FPGATE_LAND)` 本地 Cast（L1278-1285）是**逐元素标量循环**：
    #   真机是一条向量 `Cast`（≈1 个 vec op），本地却会走 `GetValue/SetValue`
    #   ⇒ 必须把它改写成直接读写 `.p`，否则 c1 的 prep 假出 448 get + 448 set（n=448 时正好等于 n，极易误读）。
    ('    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
     '    PH_ADD(13); for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }', 1),
    ('    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
     '    PH_ADD(13); for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }', 1),
]

# ---------------------------------------------------------------------------
# 3) 驱动补丁：入口复刻 + x/y 32 B 对齐
# ---------------------------------------------------------------------------
PH_ENTRY_TXT = r'''
// ===== [floors4] 逐字复刻 radius() L6299-6392 的薄路径入口 =====
//   原驱动直接调 RadiusRunRange ⇒ 绕过薄路径；判题 c1/c7(/c8) 实际走的是 RadiusSmallDirect。
template <int DD, bool FP16>
static void PH_ENTRY(RadiusCoreArgs a) {
    const int64_t ze = a.m * a.k;
    const bool fastOK =
        (a.n >= 64) && (a.n <= 2048) && (a.k > 0) && (a.k <= 64) &&
        ((DD == 2) || (DD == 3)) && (a.r > 0.0f) && (a.m <= 1048575) &&
        ((((uint64_t)(uintptr_t)a.o0) & 63ULL) == 0ULL) &&
        ((((uint64_t)(uintptr_t)a.x) & 31ULL) == 0ULL);
    ++g_thin_try;
    if (fastOK) {
        const int64_t bn = a.bn;
        const int64_t bid = a.bid;
        const bool kAli = ((a.k & 7LL) != 0LL);
        const int64_t qa = ((a.k & 3LL) == 0LL) ? 1LL : (((a.k & 1LL) == 0LL) ? 2LL : 4LL);
        int64_t q0 = a.m * bid / bn;
        int64_t q1 = a.m * (bid + 1) / bn;
        bool okEnt = true;
        if (kAli) {
            q0 = ((q0 + qa - 1) & ~(qa - 1));
            q1 = ((q1 + qa - 1) & ~(qa - 1));
            if (q1 > a.m) { q1 = a.m; }
            const int64_t maxNq = ((a.m + bn - 1) / bn) + qa;
            const int64_t kpad0 = (a.k + 7LL) & ~7LL;
            if (((ze & 3LL) != 0LL) || (maxNq * kpad0 > 1024LL)) { okEnt = false; }
        }
        const int64_t nq = q1 - q0;
        if (okEnt && (nq > 0) && (kAli || (nq <= 16 && nq * a.k <= 1024))) {
            RadiusCoreArgs fa = a;
            fa.q0 = q0;
            fa.q1 = q1;
            fa.o1 = a.o0 + ze;
            const bool hit = RadiusSmallDirect<DD, FP16>(fa, q0, q1, 0, ze, 0, ze, true);
            if (hit) { ++g_thin_hit; return; }
        }
    }
    RadiusRunRange<DD, FP16>(a);
}
'''
DRV_PATCH = [
    # x / y 拷进 32 B 对齐缓冲（真机 GM 基址恒对齐）
    ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
     '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());',
     '    static thread_local std::vector<uint8_t> xal, yal;\n'
     '    static thread_local int64_t xoff = 0, yoff = 0;\n'
     '    xal.assign(c.xbuf.size() + 64, 0); yal.assign(c.ybuf.size() + 64, 0);\n'
     '    xoff = (int64_t)(((uint32_t)32u - ((uint32_t)(uintptr_t)xal.data() & 31u)) & 31u);\n'
     '    yoff = (int64_t)(((uint32_t)32u - ((uint32_t)(uintptr_t)yal.data() & 31u)) & 31u);\n'
     '    for (size_t i = 0; i < c.xbuf.size(); ++i) { xal[(size_t)xoff + i] = c.xbuf[i]; }\n'
     '    for (size_t i = 0; i < c.ybuf.size(); ++i) { yal[(size_t)yoff + i] = c.ybuf[i]; }\n'
     '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(xal.data() + xoff);\n'
     '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(yal.data() + yoff);', 1),
]

CASES = [
    # label, n, m, d, k, r, dtype, bx, by, bn, 依据
    ('c1 n448 m75 k32 d3 f32 b1 bn12',   448,  75, 3, 32, 6.0, 'f32', 1, 1, 12,
     '判题 c1：n=448（FACTS:2274 + v2563 判题机"6 轮"锚点）、m=75（v2337）、k=32（K<64 列）'),
    ('c1 n448 m75 k32 d3 f32 b1 bn1',    448,  75, 3, 32, 6.0, 'f32', 1, 1,  1,
     '同上 bn=1：验 prep 的固定项（造表/点 DMA）与 bn 无关，只差 y 的 lane'),
    ('c1 n2048 m75 k32 d3 f32 b1 bn12', 2048,  75, 3, 32, 6.0, 'f32', 1, 1, 12,
     'n 上界括档：内核 L2669 旧注释自称 as=2048（n>=1793），与 n=448 冲突'),
    ('c7 n448 m75 k32 d3 f16 b1 bn12',   448,  75, 3, 32, 6.0, 'f16', 1, 1, 12,
     '§0.3② {1,7} 同 shape 只差 dtype ⇒ 形状借用 c1'),
    ('c7 n2048 m75 k32 d3 f16 b1 bn12', 2048,  75, 3, 32, 6.0, 'f16', 1, 1, 12,
     'n 上界括档'),
    ('c8 n1770 m76 k37 d2 f16 by2 bn19', 1770, 76, 2, 37, 6.0, 'f16', 1, 2, 19,
     '薄路径分支：4|ze（76*37=2812）；m 代理 [UNKNOWN]'),
    ('c8 n1770 m75 k37 d2 f16 by2 bn19', 1770, 75, 2, 37, 6.0, 'f16', 1, 2, 19,
     '厚路径分支：4∤ze（75*37=2775 ⇒ 入口退化）；同一格两条路都量'),
    ('c8 n1770 m76 k37 d2 f32 by2 bn19', 1770, 76, 2, 37, 6.0, 'f32', 1, 2, 19,
     'dtype 争议：简报写 c8=fp32，AGENTS §0.3 写 fp16'),
    ('c2 n1770 m75 k37 d2 f32 bx2 bn19', 1770, 75, 2, 37, 6.0, 'f32', 2, 1, 19,
     'c2 必走厚路径（SmallDirect 的 segA=false 把 bx>1 全打回）'),
    ('c2 n448 m75 k32 d2 f32 bx2 bn19',   448, 75, 2, 32, 6.0, 'f32', 2, 1, 19,
     'n 下界括档（若 c2 的 n 也是 448）'),
    ('c8 n448 m76 k37 d2 f16 by2 bn19',   448, 76, 2, 37, 6.0, 'f16', 1, 2, 19,
     'n 下界括档（c8 的 n 在 448 / ≈1770 之间有冲突）'),
]


def build_exe():
    shim = RS.SHIMBASE
    shimtxt = RS.SHIMTXT
    _o = '    ++g_n_vec;\n    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }'
    assert shimtxt.count(_o) == 1, 'shim_sort.h 的 float<-int32 Cast 锚点缺失'
    shimtxt = shimtxt.replace(_o, '    ++g_n_vec; PH_ADD(0);\n'
                                  '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }')
    for old, new in GLOBAL_PATCH:
        n = shim.count(old)
        assert n >= 1, 'shim 全局锚点缺失: %s' % old
        shim = shim.replace(old, new)
        print('  shim  %-16s ×%d' % (old, n))
    for old, new, k in SHIM_PATCH:
        n = shim.count(old)
        assert n == k, 'shim 锚点命中 %d != %d: %s' % (n, k, old[:60])
        shim = shim.replace(old, new)
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    for old, new, k in DRV_PATCH:
        n = drv.count(old)
        assert n == k, '驱动锚点命中 %d != %d' % (n, k)
        drv = drv.replace(old, new)
    nc = drv.count('RadiusRunRange<DD, FP16>(av[(size_t)bid])')
    assert nc == 2, '驱动入口锚点数 = %d（应 2：CSR 回落 + 顺序档）' % nc
    drv = drv.replace('RadiusRunRange<DD, FP16>(av[(size_t)bid])',
                      'PH_ENTRY<DD, FP16>(av[(size_t)bid])')
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    for old, new, k in CORE_PATCH:
        n = core.count(old)
        assert n == k, 'kernel 锚点命中 %d != %d: %s' % (n, k, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/floors4/floor_probe.py)  pkg=%s' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL2, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', shim, shimtxt,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, PH_ENTRY_TXT, RS.RUNTIME, drv + DUMP2,
    ]
    tu = os.path.join(MYD, '_tu_%s.cpp' % PKG)
    exe = os.path.join(MYD, '_%s.exe' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0, len('\n'.join(parts).encode('utf-8'))


def parse_ph(err):
    d = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('PH '):
            t = ln.split()
            ph = t[1]
            for i in range(16):
                d['%s.%s' % (ph, NAMES[i])] = int(t[2 + i])
        elif ln.startswith('PHX '):
            for it in ln[4:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d[kv[0]] = int(kv[1])
        elif ln.startswith('PHD '):
            for it in ln[4:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d['dbg.' + kv[0]] = int(kv[1])
    return d


def cycles(ph, st):
    """prep/body 的串行 op 价（cycle）。元素数不计（与算术重叠，见 REPORT §4）。"""
    c = 0.0
    for k, pr in PRICE.items():
        c += pr * st.get('%s.%s' % (ph, k), 0)
    return c


def main():
    want = sys.argv[1] if len(sys.argv) > 1 else ''
    exe, cdt, nbytes = build_exe()
    print('=' * 126)
    print('[floors4] pkg=%s  TU=%.1f KB  编译 %.1f s  OUTD=%s'
          % (PKG, nbytes / 1024.0, cdt, os.path.relpath(MYD, ROOT).replace('\\', '/')))
    print('=' * 126)
    print('%-34s %-5s %-5s %-4s %-8s %-6s %-6s %-6s %-6s %-6s %-6s'
          % ('case', 'diff', 'thin', 'phh', 'rounds', 'pvec', 'pbar', 'pget', 'pset', 'pcast', 'pgath'))
    rows = []
    bad = []
    for (label, n, m, d, k, r, dt, bx, by, bn, why) in CASES:
        if want and want not in label:
            continue
        nm = label.replace(' ', '_')
        c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=bx, by=by, half=400)[1]
        out = os.path.join(MYD, 'out_%s.txt' % nm)
        raw, err = ab.run(exe, c, out, bn)
        if raw is None:
            print('%-34s CRASH %s' % (label, (err or '')[-140:]))
            bad.append((label, 'CRASH'))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = parse_ph(err)
        if not st:
            print('%-34s NO-COUNTER %s' % (label, (err or '')[-140:]))
            bad.append((label, 'NOCOUNTER'))
            continue
        thin = '%d/%d' % (st.get('thin_hit', 0), bn)
        print('%-34s %-5s %-5s %-4d %-8s %-6d %-6d %-6d %-6d %-6d %-6d'
              % (label, 'PASS' if ok else 'DIFF', thin, st.get('phhits', 0),
                 '%d/%d' % (st.get('rounds_prep', 0), st.get('rounds_body', 0)),
                 st.get('prep.vec', 0), st.get('prep.bar', 0), st.get('prep.get', 0),
                 st.get('prep.set', 0), st.get('prep.cast', 0), st.get('prep.gath', 0)))
        if not ok:
            print('     └ %s %s' % (msg, det))
            bad.append((label, 'DIFF'))
        rows.append((label, n, m, d, k, dt, bx, by, bn, st, why))
        if st.get('dbg.dPreBatch', 0) != 0 or st.get('dbg.setPreBatch', 0) != 0:
            print('     └ [dbg] 进批循环前 get=%d set=%d（解交错前 get=%d set=%d）'
                  % (st.get('dbg.dPreBatch', 0), st.get('dbg.setPreBatch', 0),
                     st.get('dbg.dPostDeint', 0), st.get('dbg.setPostDeint', 0)))

    print('-' * 126)
    print('%-34s %-4s %-6s %-6s %-6s %-6s %-6s %-6s %-6s %-6s %-7s %-7s'
          % ('case', 'bn', 'vec', 'bar', 'get', 'set', 'getgm', 'gath', 'cast', 'flag',
             'cycle', 'us@1.365'))
    for (label, n, m, d, k, dt, bx, by, bn, st, why) in rows:
        cy = cycles('prep', st)
        print('%-34s %-4d %-6d %-6d %-6d %-6d %-6d %-6d %-6d %-6d %-7.0f %-7.3f'
              % (label, bn,
                 st.get('prep.vec', 0), st.get('prep.bar', 0), st.get('prep.get', 0),
                 st.get('prep.set', 0), st.get('prep.getgm', 0), st.get('prep.gath', 0),
                 st.get('prep.cast', 0), st.get('prep.flag', 0), cy, cy / CLK_GHZ / 1e3))
    print('-' * 126)
    print('每核 prep（判题地板用这一栏：核心并行 ⇒ 地板 = t0(cap) + 每核 prep，不是 Σ）')
    print('%-34s %-4s %-10s %-10s %-9s %-9s %-7s'
          % ('case', 'bn', 'PCcycle', 'PCus@1.365', 'Σcycle', 'Σus', 'Σcycle/PC'))
    for (label, n, m, d, k, dt, bx, by, bn, st, why) in rows:
        cy = cycles('prep', st)
        pc = cy / float(bn if bn else 1)
        print('%-34s %-4d %-10.1f %-10.3f %-9.0f %-9.3f %-7.2f'
              % (label, bn, pc, pc / CLK_GHZ / 1e3, cy, cy / CLK_GHZ / 1e3,
                 cy / max(1.0, pc)))
    print('-' * 126)
    print('原始计数（每行 16 个数，顺序 = %s）' % ','.join(NAMES))
    for (label, n, m, d, k, dt, bx, by, bn, st, why) in rows:
        print('  %-34s prep %s' % (label, ' '.join('%d' % st.get('prep.' + x, 0) for x in NAMES)))
        print('  %-34s body %s' % ('', ' '.join('%d' % st.get('body.' + x, 0) for x in NAMES)))
    print('=' * 126)
    print('结论: %s' % ('全部 PASS' if not bad else 'FAIL %s' % bad))
    print('RESULT: %s' % ('PASS' if not bad else 'FAIL'))


if __name__ == '__main__':
    main()
