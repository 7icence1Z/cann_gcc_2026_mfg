# -*- coding: utf-8 -*-
"""v1862-us4-qpack 专用门禁 —— `RadiusSmallDirect` 的 **QT 路查询宽向量打包**（新建脚本，不在冻结区）。

## 为什么必须新建这个脚本（常设五道门禁对这条路径的判断力是**零**）

1. **常设门禁从不实例化 `RadiusSmallDirect`。**
   `build/research/2dtile/drv.cpp` 写的是 `RadiusRunRange<DD, FP16>(a);`（`SMALL_US` 默认 **false**）
   ⇒ `if constexpr (SMALL_US)` 段被整块丢弃 ⇒ 那个函数**本地一次都没编过**。
   本脚本把那一行在**内存里**改成 `RadiusRunRange<DD, FP16, true>(a)`（不落盘、不改任何既有文件）。

2. **32 B 写粒度 / `Gather` 的 `dst` 对齐在本地 shim 里完全没有规则**（`LocalTensor::operator[]` 只是 `p + pos`）。
   本包的核心不变量恰恰是**掩码分片恒 32 B 对齐**（`alP = ceil256(n)` ⇒ 每条查询掩码 `alP/8` 字节），
   所以在 TU 里给 9 个向量/搬运 API 的**每个张量实参**注入 `V1862_UACHK`：
   UB 字节偏移 `& 31 != 0` ⇒ 记一次违规；同时记分母 `UB_OPS`（**分母是陷阱存活的证据**：
   `UB_OPS == 0` 说明检查根本没跑，不是"没问题"）。**严格级断言只在 `RadiusSmallDirect` 内生效**
   （`g_ub_arm`），因为既有 `cells` 臂本来就用了 4 B 偏移的掩码字（`_api_Gather.txt` L204 的硬约束只覆盖 `Gather.dst`）。
   **陷阱存活自检**：`compose(vec=True, tag='T', bad=True)` 故意造一个偏移 `+4` 的 `Duplicate`
   ⇒ 要求那一次 `UB_BAD >= 1`；**陷阱不许是"永远 0 的死断言"**（`AGENTS §9 ⑤/⑳`）。

3. **机制是否真的触发，本地桩看不出来**（`T=1` 也会逐字节对）。本脚本在 TU 里给内核注入
   `g_qt_batch / g_qt_b2 / g_qt_q2` 三个计数器（**只在内存 TU 里，内核源码里没有**），
   并把期望值用 Python 按 `q0 = m*bid/bn` 的分区公式**独立重算**后逐用例断言。

4. **op 数账也要实证**：脚本额外编一列 `P` = 父包 `ops/radius/v1791-small-direct-gm` 的同一函数，
   逐用例比较 shim 的 `g_n_vec`（向量 op 调用数）：
   * `n <= 1024` 且 `qtMax >= 2` 且每核 `nq >= 2` ⇒ `VEC(B) < VEC(P)`（打包真的把 op 数压下去了）；
   * `qtMax == 1`（`n > 1024`）**或** 每核 `nq == 1` ⇒ `VEC(B) == VEC(P)` **逐 op 相等**
     （"自动退化、零损失"的实证：两条退化带都取 `wq == al`，连尾部投毒范围都与 v1791 同一份）。

## 用例矩阵（三类，缺一类就有语义洞）

* **A 类 · 形状 × `n` 扫描**：`c1`(f32,D=3) / `c7`(f16,D=3) / `c8`(f16,D=2,`bx=1 by=3`) 三个形状，
  `bn = 20`（判题拓扑，`nq = 3..4`），`n ∈ {64, 256, 448, 449, 512, 1000, 1024, 1025, 2048}`，
  `ignSame = false/true` 两列（54 条）。`n = 448` 是 c1/c7 的真形状（⇒ `alP = 512`、`qtMax = 4`、
  每核 4 条查询 1 批打完）；`n = 1000/1024` ⇒ `qtMax = 2`（批 2 条）；`n = 1025/2048` 是 `qtMax == 1` 退化带；
  `n = 449/513` 是非 256 倍数（`alP` 补齐区非空）。**`ignSame` 列不构造成同一点集**：
  `same=True` 只在 `m == n` 时合法（`radius_ref.dump_case` 会拦 `ptr_y[-1] != m`），而内核与 oracle 都按
  **全局号 `j == i`** 无条件剔除（题面 L279 口径）⇒ 点集不同时 `ignSame=true` 仍覆盖
  `d2.SetValue(t*wq + qi, GRID_FAR)` 这条投毒路径。**真·同点集**见 C 类的 `selfset-*`。
* **B 类 · `nq = 1..16` 全覆盖**（32 条）：`m = 20*nq`、`bn = 20` ⇒ 每核**恰好** `nq` 条查询（分区整除），
  `ignSame` 两列。这是 `QT` 打包的批边界唯一能精确控住的办法（`nq = 5,6,7` 覆盖"批 4 + 余数"）。
* **C 类 · 闸边界 / 脏尾 / 行步长 / 同点集 / ms 拓扑**（20 条）：`n=63` / `nq=17` / `r=0` / `k=72` / `bx>1`
  （都应 **fail-closed 回退**，且 `SD_NQ == 0`）；`k=8/40/64`（行步长 `rowOff*4` 的 32 B 边界，`k=40` 不是 8 的倍数）；
  `n=513/449`+查询全在原点（**脏尾**：`[n, alP)` 若没被 `GRID_FAR` 投毒、或掩码跨到查询外，
  输出里就会冒出 `j >= n`）；`selfset-n64/n256/n320`（`m == n` 真自环剔除）；
  `selfset-n448-bn40` / `c1like-n448-bn40` 是**判题 ms 拓扑 `bn=40`**（AGENTS §9 ⑳ 要求：任何依赖每核工作量/
  分区的分支，只跑 `bn=1` 的老门禁等于没跑）；`dense-half4-n448/n2048` 是稠密命中（掩码几乎全 1）。

## 用法

    python -X utf8 -B build/v1862_qpack/test_v1862.py [包名，默认 v1862-us4-qpack] [-v] [--no-parent]

判据：`RESULT: PASS` = `A==B` 逐字节 + 每核 `SD_NQ`/`SD_OK` 符合预期 + `DC_MIS == 0`
      + `UB_IN == 0` 且 `UB_OPS > 0` + 陷阱存活 `UB_BAD >= 1` + `QT` 计数与 Python 重算相等
      + `VEC` 的 P/B 关系符合上面第 4 条 + 无哨兵穿越 + 源码锚点在位。
⚠️ 本脚本只证**语义 / 落盘 / 对齐 / op 数**，**对 µs 零信息**（`AGENTS §7`：仿真不能当性能证据）。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
NO_PARENT = '--no-parent' in sys.argv
PKG = argv[0] if argv else 'v1862-us4-qpack'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v1791-small-direct-gm', 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
assert os.path.isfile(PARENT), PARENT

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

import numpy as np  # noqa: E402

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
NB = 2048  # 内核 `constexpr uint32_t NB = 2048u;`

# ----------------------------------------------------------------------------- TU 注入体
PRE = '''
// ===== [v1862_qpack 注入 · 只在本 TU 内生效，不改任何既有文件] =====
//   g_dc_gm / g_dc_mis : GM->UB DataCopy 次数 / 基址非 32 B 对齐次数（真机后者 = vector core exception）
//   g_sd_ok / g_sd_nq   : RadiusSmallDirect 命中次数 / 命中覆盖的查询总数
//   g_ub_*              : 向量/搬运 op 张量实参的 UB 字节偏移 32 B 检查（见 docstring 第 2 条）
//   g_qt_*              : [v1862] QT 打包批计数（batch 总数 / T>=2 的批数 / T>=2 批覆盖的查询数）
static long long g_dc_gm = 0;
static long long g_dc_mis = 0;
static long long g_sd_ok = 0;
static long long g_sd_nq = 0;
static long long g_ub_bad = 0;      // 全部违规（含 info 级）
static long long g_ub_ops = 0;      // 被检查的张量实参总数（分母：`UB_OPS == 0` = 检查根本没跑）
static long long g_ub_in = 0;       // **严格级**违规，且发生在 RadiusSmallDirect 内 ⇒ 唯一被断言的量
static long long g_ub_aux = 0;      // **info 级**违规（只报不判：读侧实参）
static int       g_ub_arm = 0;      // >0 = 正处在 RadiusSmallDirect 里
static long long g_sd_v = 0;        // [v1862] RadiusSmallDirect 函数体内的向量 op 总数（隔离造表开销）
static long long g_qt_batch = 0;
static long long g_qt_b2 = 0;
static long long g_qt_q2 = 0;
// 两级口径（依据：32 B 是**写/搬运粒度**与 `Gather.dst` 的硬要求，`_api_Gather.txt` L204；
//   **读**侧实参（Adds.src / Gather.off …）在真机上按元素粒度访问 ⇒ info 级只报不判。）
#define V1862_UACHKV(t, op, tier) do { \\
    ++g_ub_ops; \\
    const unsigned long long _uo = (unsigned long long)((uintptr_t)(const void *)((t).p) \\
                                    - (uintptr_t)(const void *)::AscendC::g_vec_ub); \\
    if ((_uo & 31ull) != 0ull) { \\
        ++g_ub_bad; \\
        if ((tier) == 0) { ++g_ub_aux; } else if (g_ub_arm) { ++g_ub_in; } \\
        if (g_ub_bad <= 6) { fprintf(stderr, "V1862 UBALIGN %s off=%llu tier=%d arm=%d\\n", (op), _uo, (tier), g_ub_arm); } \\
    } \\
} while (0)
#define V1862_UACHK(t) V1862_UACHKV(t, #t, 1)
'''

# 报告器必须放在 shim **之后**（要引用 `AscendC::g_n_vec` 这个桩内静态计数）
PRE2 = '''
// ===== [v1862_qpack 注入 · 报告器（必须晚于 shim：读 AscendC::g_n_vec）] =====
struct V1862Rep {
    ~V1862Rep() {
        fprintf(stderr, "V1862 DC_GM=%lld DC_MIS=%lld SD_OK=%lld SD_NQ=%lld"
                        " UB_BAD=%lld UB_OPS=%lld UB_IN=%lld UB_AUX=%lld"
                        " QT_BATCH=%lld QT_B2=%lld QT_Q2=%lld SDV=%lld VEC=%lld\\n",
                g_dc_gm, g_dc_mis, g_sd_ok, g_sd_nq,
                g_ub_bad, g_ub_ops, g_ub_in, g_ub_aux,
                g_qt_batch, g_qt_b2, g_qt_q2, g_sd_v, ::AscendC::g_n_vec);
    }
};
static V1862Rep g_v1862_rep;
'''

DC_OLD = ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
          '    ++g_n_dcc; ++g_n_dc;')
DC_NEW = ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
          '    ++g_dc_gm;\n'
          '    if ((((uintptr_t)(const void *)src.p) & 31u) != 0u) { ++g_dc_mis; }\n'
          '    V1862_UACHK(dst);\n'
          '    ++g_n_dcc; ++g_n_dc;')

# 每个向量/搬运 API 的**张量实参**加断言。
#   tier 1 = 严格（写粒度 / `Gather.dst` / `CompareScalar.dst` / `GatherMask.mask`，真机硬约束）
#   tier 0 = info（读侧实参，只报不判）
UB_PATCHES = [
    ('inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;',
     'inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;\n'
     '    V1862_UACHKV(dst, "Duplicate.dst", 1);'),
    ('inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     'inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;\n'
     '    V1862_UACHKV(dst, "Adds.dst", 1); V1862_UACHKV(src, "Adds.src", 0);'),
    ('inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     'inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;\n'
     '    V1862_UACHKV(dst, "Muls.dst", 1); V1862_UACHKV(src, "Muls.src", 0);'),
    ('inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     'inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;\n'
     '    V1862_UACHKV(dst, "Add.dst", 1); V1862_UACHKV(a, "Add.a", 0); V1862_UACHKV(b, "Add.b", 0);'),
    ('inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     'inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;\n'
     '    V1862_UACHKV(dst, "Mul.dst", 1); V1862_UACHKV(a, "Mul.a", 0); V1862_UACHKV(b, "Mul.b", 0);'),
    ('inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    (void)rm;',
     'inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    (void)rm;\n'
     '    V1862_UACHKV(dst, "CastH2F.dst", 1); V1862_UACHKV(src, "CastH2F.src", 0);'),
    ('inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    (void)rm;',
     'inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    (void)rm;\n'
     '    V1862_UACHKV(dst, "CastF2H.dst", 1); V1862_UACHKV(src, "CastF2H.src", 0);'),
    # Gather：dst 必须 32 B 对齐（官方 `_api_Gather.txt` L204）—— 本仓真机踩过的那条
    ('                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {',
     '                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {\n'
     '    V1862_UACHKV(dst, "Gather.dst", 1); V1862_UACHKV(src, "Gather.src", 0);\n'
     '    V1862_UACHKV(srcOffset, "Gather.off", 0);'),
    # GatherMask：dst 严格；src info；**mask 从 info 升为严格** —— 本包的全部价值就压在这条不变量上
    ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;',
     '    (void)srcMode; ++g_n_vec; ++g_n_gmsk;\n'
     '    V1862_UACHKV(dst, "GatherMask.dst", 1); V1862_UACHKV(src, "GatherMask.src", 0);\n'
     '    V1862_UACHKV(mask, "GatherMask.mask", 1);'),
    # CompareScalar：掩码是**向量写**（按 32 B 块落 UB）⇒ 严格
    ('                          CMPMODE m, uint32_t calCount) {\n    ++g_n_vec; ++g_n_cmp;',
     '                          CMPMODE m, uint32_t calCount) {\n'
     '    V1862_UACHKV(dst, "CompareScalar.dst", 1);\n'
     '    ++g_n_vec; ++g_n_cmp;'),
    # DataCopyPad(UB->GM)：MTE3 源也是 32 B 粒度
    ('inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
     '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);',
     'inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
     '    V1862_UACHKV(src, "DataCopyPadOut.src", 1);\n'
     '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);'),
]

# drv：唯一改动 = SMALL_US 由默认 false 改成 true（+ 每核回退检测）
DRV_OLD = '        RadiusRunRange<DD, FP16>(a);'
DRV_NEW = ('        { const long long okb = g_sd_ok;\n'
           '          RadiusRunRange<DD, FP16, true>(a);\n'
           '          if (g_sd_ok == okb) { fprintf(stderr, "V1862 FALLBACK bid=%lld\\n", (long long)bid); } }')
# 陷阱存活自检（只给 tag='T' 那一份编译）：故意造一个 UB 偏移 = 4 的向量写 ⇒ UB_BAD 必须 >= 1
DRV_BAD = ('\n        { AscendC::LocalTensor<int32_t> bt(AscendC::TPosition::VECCALC, 4u, 64u);\n'
           '          AscendC::Duplicate(bt, (int32_t)-1, 8u); }\n')

# drv 夹具保真：真机的 x / y / out 三块 GM 都是框架按 512 B 分配的，而 std::vector 只保证 16 B。
#   吸附只改"内存在哪儿"，不改任何字节、不改分区、不改语义。
DRV_XY_OLD = ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());')
DRV_XY_NEW = ('    // [v1862_qpack] 把 x/y 拷进 512 B 对齐的静态缓冲（真机 GM 基址就是 512 B 对齐的）\n'
              '    static uint8_t g_xa[262144] __attribute__((aligned(512)));\n'
              '    static uint8_t g_ya[262144] __attribute__((aligned(512)));\n'
              '    memcpy(g_xa, c.xbuf.data(), c.xbuf.size());\n'
              '    memcpy(g_ya, c.ybuf.data(), c.ybuf.size());\n'
              '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(g_xa);\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(g_ya);')
DRV_BIG_OLD = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_BIG_NEW = ('    // [v1862_qpack] out 基址吸附到 64 B（真机 512 B 对齐；多留 64 个 int64 余量给哨兵）\n'
               '    static std::vector<int64_t> bigv;\n'
               '    bigv.assign((size_t)(2 * E + 2 * PAD) + 64, 424242);\n'
               '    int64_t *bigp = bigv.data();\n'
               '    int64_t *big = bigp + (int64_t)(((64u - ((uintptr_t)bigp & 63u)) & 63u) / 8u);')
DRV_O0_OLD = '    __gm__ int64_t *o0 = big.data() + PAD;'
DRV_O0_NEW = '    __gm__ int64_t *o0 = big + PAD;'

# core：记录 SmallDirect 命中（用于"每核 ok 计数 + Σnq == m"）
CORE_OLD = '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CORE_NEW = ('        { g_ub_arm = 1;\n'
            '          const long long va_ = ::AscendC::g_n_vec;\n'
            '          const bool ok_ = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
            '          g_sd_v += (::AscendC::g_n_vec - va_);\n'
            '          g_ub_arm = 0;\n'
            '          if (ok_) { ++g_sd_ok; g_sd_nq += (qs1 - qs0); }\n'
            '          if (ok_) { return; } }')

# [v1862] 机制计数器注入：只在子包（有这条锚点）里生效
QT_OLD = '        const uint32_t totAl = T * wq;'
QT_NEW = ('        ++g_qt_batch;\n'
          '        if (T >= 2u) { ++g_qt_b2; g_qt_q2 += (long long)T; }\n'
          '        const uint32_t totAl = T * wq;')


def patch_shim(shim):
    assert shim.count(DC_OLD) == 1, 'DataCopy 注入锚点不唯一'
    shim = shim.replace(DC_OLD, DC_NEW)
    for o, n in UB_PATCHES:
        c = shim.count(o)
        assert c == 1, 'UB 对齐陷阱锚点命中 %d 次（要求 1）: %r' % (c, o[:56])
        shim = shim.replace(o, n)
    return shim


def patch_drv(drv, bad=False):
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    assert drv.count(DRV_OLD) == 1, 'drv 调用点锚点不唯一'
    drv = drv.replace(DRV_OLD, DRV_NEW + (DRV_BAD if bad else ''))
    for o, n in ((DRV_XY_OLD, DRV_XY_NEW), (DRV_BIG_OLD, DRV_BIG_NEW), (DRV_O0_OLD, DRV_O0_NEW)):
        assert drv.count(o) == 1, 'drv 对齐补丁锚点不唯一: %r' % o[:40]
        drv = drv.replace(o, n)
    return drv


def compose(vec, tag, bad=False, kernel=None):
    """tag: 'A'(标量 oracle) / 'B'(本包向量) / 'P'(父包向量，只比 op 数) / 'T'(陷阱自检)。"""
    kernel = kernel or KERNEL
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = patch_shim(f.read())
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = patch_drv(f.read(), bad=bad)
    core = ab.SIM.extract_core(kernel)
    if vec:
        assert core.count(CORE_OLD) == 1, 'SmallDirect 调用点锚点不唯一'
        core = core.replace(CORE_OLD, CORE_NEW)
    if QT_OLD in core:
        assert core.count(QT_OLD) == 1, 'QT 批锚点不唯一'
        core = core.replace(QT_OLD, QT_NEW)
    elif vec and tag != 'P':
        raise SystemExit('子包里找不到 QT 批锚点（机制没写进去？）: %r' % QT_OLD)
    parts = [
        '// 自动生成，勿手改（build/v1862_qpack/test_v1862.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, PRE,
        shim, PRE2,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（oracle）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    s = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if s.returncode != 0:
        sys.stderr.write((s.stdout or '') + (s.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def run_case(exe, case, out, bn):
    ab.REF.dump_case(case, ab.CASE)
    p = subprocess.run([exe, ab.CASE, out, '1', str(bn)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = p.stderr or ''
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, err


KEYS = ('DC_GM', 'DC_MIS', 'SD_OK', 'SD_NQ', 'SDV', 'UB_BAD', 'UB_OPS', 'UB_IN', 'UB_AUX',
        'QT_BATCH', 'QT_B2', 'QT_Q2', 'VEC')


def trace(err):
    d = dict((k, 0) for k in KEYS)
    d['FALLBACK'] = 0
    for ln in err.split('\n'):
        if ln.startswith('V1862 DC_GM='):
            for it in ln[len('V1862 '):].split():
                k, v = it.split('=')
                if k in d:
                    d[k] = int(v)
        elif ln.startswith('V1862 FALLBACK'):
            d['FALLBACK'] += 1
    return d


# ----------------------------------------------------------------------------- 期望值（Python 独立重算）
def alP_of(n):
    return (n + 255) // 256 * 256


def qtmax_of(n):
    return NB // alP_of(n)


def nq_range(m, bn, bid):
    return (m * (bid + 1)) // bn - (m * bid) // bn


def expect_qt(m, bn, n):
    """按内核的批循环重算 (batch 数, T>=2 的批数, T>=2 批覆盖的查询数)。"""
    qt = qtmax_of(n)
    nb = b2 = q2 = 0
    for bid in range(bn):
        r = nq_range(m, bn, bid)
        while r > 0:
            T = qt if r > qt else r
            nb += 1
            if T >= 2:
                b2 += 1
                q2 += T
            r -= T
    return nb, b2, q2


# ----------------------------------------------------------------------------- 用例矩阵
def C(name, n, m, d, k, r, dt='f32', ign=False, half=4, px=None, py=None, bn=20,
      same=False, origin=False, hit=True):
    rng = np.random.default_rng(zlib.crc32(name.encode()) & 0xFFFFFFFF)
    gx = ab.cloud(rng, n, d, half)
    gy = gx.copy() if same else ab.cloud(rng, m, d, half)
    if origin:
        gy = gy.copy()
        gy[0] = np.float32(0.0)
    c = ab.REF._mk_case(gx, gy, r, k,
                        px if px is not None else [0, n],
                        py if py is not None else [0, m],
                        ignore_same=ign, dtype=dt)
    return dict(name=name, case=c, bn=bn, hit=hit, n=n, m=m, d=d, k=k)


NS = [64, 256, 448, 449, 512, 1000, 1024, 1025, 2048]
FAM = [
    ('c1like', 'f32', 3, dict()),
    ('c7like', 'f16', 3, dict()),
    ('c8like', 'f16', 2, dict(py=[0, 25, 50, 75])),   # bx=1, by=3（c8 的形态）
]

CASES = []
# ---- A 类：形状 × n 扫描 × ignSame 两列 ----
#   ⚠️ `ignSame` 列**不构造成同一点集**（`same=True` 只在 `m == n` 时合法，`radius_ref.dump_case` 会拦）：
#   内核与标量 oracle 都按**全局号 `j == i`** 剔除（题面 L279 的口径），所以"点集不同 + ignSame=true"
#   仍是有效的 A/B 语义用例（覆盖 `d2.SetValue(t*wq + qi, GRID_FAR)` 这条投毒路径）。
#   **真·同点集**另见 C 类的 `selfset-*`（`m == n`）。
for n in NS:
    for fam, dt, d, extra in FAM:
        for ign in (False, True):
            m = 75
            CASES.append(C('%s-n%d-%s%s' % (fam, n, dt, '-ign' if ign else ''), n, m, d, 32, 6.0,
                           dt=dt, ign=ign, same=False, half=400, bn=20, **extra))
# ---- B 类：nq = 1..16 全覆盖（m = 20*nq、bn = 20 ⇒ 每核恰好 nq 条） ----
for nq in range(1, 17):
    for ign in (False, True):
        CASES.append(C('nq%02d-f32d3-%s' % (nq, 'ign' if ign else 'noign'), 448, 20 * nq, 3, 32, 6.0,
                       ign=ign, same=False, half=400, bn=20))
# ---- C 类：闸边界 / 脏尾 / 行步长 / 同点集自环 ----
CASES += [
    C('n63-below-min', 63, 40, 2, 32, 6.0, half=400, hit=False),
    C('nq17-over-cap', 448, 340, 3, 32, 6.0, half=400, hit=False),
    C('r0-fallback', 448, 60, 3, 32, 0.0, half=400, hit=False),
    C('k72-not8x8', 448, 60, 3, 72, 6.0, half=400, hit=False),
    C('bx2-multibatch', 448, 60, 3, 32, 6.0, half=400, px=[0, 224, 448], py=[0, 30, 60], hit=False),
    C('k8-rowstep', 448, 320, 3, 8, 6.0, half=400),
    C('k64-rowstep', 448, 320, 3, 64, 6.0, half=400),
    C('k40-rowstep', 448, 320, 3, 40, 6.0, half=400),
    C('dense-half4-n448', 448, 320, 3, 32, 6.0, half=4),
    C('dense-half4-n2048', 2048, 320, 3, 32, 6.0, half=4),
    C('tail-n513-origin', 513, 64, 3, 32, 6.0, origin=True, half=400),
    C('tail-n449-origin', 449, 64, 3, 32, 6.0, origin=True, half=400),
    C('n257-boundary', 257, 64, 3, 32, 6.0, half=400),
    C('n65-boundary', 65, 64, 3, 32, 6.0, half=400),
    # 真·同点集自环（m == n）：内核与 oracle 都剔 `j == i`，命中集必然少一条 ⇒ 专打"投毒车道"正确性
    C('selfset-n64-bn20', 64, 64, 3, 32, 6.0, ign=True, same=True, half=400),
    C('selfset-n256-bn20', 256, 256, 3, 32, 6.0, ign=True, same=True, half=400),
    C('selfset-n320-bn20', 320, 320, 3, 32, 6.0, ign=True, same=True, half=400),
    # **判题 ms 拓扑 bn=40**（AGENTS §9 ⑳）：同一功能在 40 核下的每核 nq = 11..12
    C('selfset-n448-bn40', 448, 448, 3, 32, 6.0, ign=True, same=True, half=400, bn=40),
    C('c1like-n448-bn40', 448, 75, 3, 32, 6.0, half=400, bn=40),
    C('f16-d2-ign-pair', 448, 64, 2, 32, 6.0, dt='f16', ign=True, same=False, half=400),
]


def chk_align_math():
    """把内核的 alP / qtMax / mkW / totAl 公式在 Python 里重算一遍（n = 64..2048 全覆盖）。"""
    bad = []
    for n in range(64, 2049):
        aP = alP_of(n)
        qt = NB // aP
        wq = aP if qt >= 2 else ((n + 63) // 64 * 64)
        if aP % 256 != 0:
            bad.append(('alP%256', n, aP))
        if (aP >> 3) % 32 != 0:
            bad.append(('mkB%32', n, aP >> 3))      # 每条查询的掩码字节数必须 32 B 整数倍
        if wq < n:
            bad.append(('wq<n', n, wq))             # 毒化/比较必须覆盖全部有效 lane
        if qt * aP > NB:
            bad.append(('totAl', n, qt * aP))
        if (qt * aP) >> 3 > 256:
            bad.append(('mk8cap', n, (qt * aP) >> 3))   # 掩码总字节 <= 256 B
        if n <= 1024 and qt < 2:
            bad.append(('no-pack', n, qt))
        if n > 1024 and qt != 1:
            bad.append(('no-degen', n, qt))
    return bad


CN = ['const uint32_t alP   = (nvu + 255u) & ~255u;',
      'const uint32_t qtMax = NB / alP;',
      'const uint32_t wq    = (qtMax >= 2u && nq >= 2) ? alP : al;',
      'const uint32_t pw  = wq - pf;',
      'for (uint32_t t = 0u; t < T; ++t) { Adds(d2[t * wq], c0, -yy0[t], wq); }',
      'Mul(d2, d2, d2, totAl);',
      'Mul(tt, tt, tt, totAl);',
      'Add(d2, d2, tt, totAl);',
      'CompareScalar(mk8, d2, a.r2, CMPMODE::LE, totAl);',
      'LocalTensor<uint32_t> mkt(TPosition::VECCALC, oMK + t * mkW, wq >> 5);',
      'GatherMask(o1i[rowOff], ixi, mkt, true, nvu, {1, 1, 0, 0}, selv);',
      'if (alP > NB) { return false; }']
BAD_SRC = ['Adds(d2, c0, -yy0, al);',            # 逐查询老写法（打包后必须消失）
           'CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);',
           'mk8.ReinterpretCast<uint32_t>()',    # 老的单片掩码用法
           'Gather(o1i[rowOff + t1]']            # 历史 507015 形态


def small_direct_text():
    """只取 `RadiusSmallDirect` 的函数体：老写法在**别的函数**里合法存在（L1267 的 cells 臂），
    锚点若不限定作用域就会把"别处的正确代码"当成回潮。"""
    t = io.open(KERNEL, encoding='utf-8', newline='').read()
    k = t.index('inline bool RadiusSmallDirect(')
    i = t.index('{', t.index(')', k))
    depth = 0
    out = []
    for ln in t[i:].split('\n'):
        code = ln.split('//')[0]
        out.append(ln)
        depth += code.count('{') - code.count('}')
        if depth <= 0:
            break
    assert depth == 0, '函数体花括号没有配平（注释里有裸 `{`？）'
    body = '\n'.join(out)
    assert body.count('RadiusLoadPoint<DD, FP16>') >= 1 and 'CompareScalar(mk8, d2, a.r2' in body
    return body


def chk_src():
    t = io.open(KERNEL, encoding='utf-8', newline='').read()
    tp = io.open(PARENT, encoding='utf-8', newline='').read()
    body = small_direct_text()
    miss = [s for s in CN if s not in body]
    back = [s for s in BAD_SRC if s in body]
    # `(float)(<无符号表达式>)` = AICore 编译错误（AGENTS §4 第 7 条）。两路判据：
    #   ① 本包**一个 `(float)` 都不许新增**（父子计数相等）；② 不允许出现 `(float)(x OP y)` 形态的嫌疑行。
    import re
    fu = [(i + 1, l.strip()) for i, l in enumerate(t.split('\n'))
          if re.search(r'\(float\)\s*\(\s*(?:u?int(?:8|16|32|64)_t|\w+)\s*[*/+]', l)]
    return miss, back, t.count('\r\n'), fu, t.count('(float)'), tp.count('(float)')


def main():
    print('=' * 132)
    print('[v1862_qpack] %s —— QT 路查询宽向量打包：语义 / 32 B 掩码对齐 / 脏尾 / 机制计数 / op 数账' % PKG)
    print('=' * 132)

    miss, back, crlf, fu, nc, np_ = chk_src()
    print('  源码锚点: %s' % ('OK（%d 条）' % len(CN) if not miss else ('缺口 %r' % miss)))
    print('  老写法回潮反证: %s' % ('OK' if not back else ('回潮 %r' % back)))
    print('  CRLF=%d   (float) 计数 子=%d 父=%d（不许新增）  嫌疑行=%d %r'
          % (crlf, nc, np_, len(fu), fu[:3]))
    badm = chk_align_math()
    print('  对齐/步长公式(Python 重算 n=64..2048): %s' % ('OK' if not badm else ('BAD %r' % badm[:4])))

    fails = 0
    fails += 1 if miss else 0
    fails += 1 if back else 0
    fails += 1 if crlf else 0
    fails += 1 if fu or nc > np_ else 0
    fails += 1 if badm else 0

    exeA = compose(False, 'A')
    exeB = compose(True, 'B')
    exeP = None if NO_PARENT else compose(True, 'P', kernel=PARENT)
    # 陷阱存活自检：故意造一个偏移 +4 的 Duplicate ⇒ UB_BAD 必须 >= 1
    exeT = compose(True, 'T', bad=True)
    csT = CASES[0]
    _, errT = run_case(exeT, csT['case'], os.path.join(OUTD, '_trap_probe.txt'), csT['bn'])
    tbT = trace(errT)
    live = tbT['UB_BAD'] >= 1
    print('  陷阱存活自检(故意 +4 偏移的 Duplicate ⇒ UB_BAD>=1): %s  (UB_BAD=%d)'
          % ('OK' if live else '<<< 死断言', tbT['UB_BAD']))
    if not live:
        fails += 1

    hdr = ('  %-24s %5s %5s %2s %3s %3s %4s %-6s %6s %6s %6s %6s %6s %6s %6s %6s %6s %6s' %
           ('case', 'n', 'm', 'd', 'k', 'bn', 'nq', 'A==B', 'SD_OK', 'SD_NQ', 'QT_Q2', 'expQ2',
            'VEC_P', 'VEC_B', 'SDV_P', 'SDV_B', 'UB_IN', 'DC_MIS'))
    print(hdr)
    print('  ' + '-' * 146)
    for cs in CASES:
        outA = os.path.join(OUTD, '_%s_%s.A.txt' % (PKG, cs['name']))
        outB = os.path.join(OUTD, '_%s_%s.B.txt' % (PKG, cs['name']))
        rawA, errA = run_case(exeA, cs['case'], outA, cs['bn'])
        rawB, errB = run_case(exeB, cs['case'], outB, cs['bn'])
        ver = ab.cmp_bytes(rawA, rawB)
        tb = trace(errB)
        tp = dict((k, 0) for k in KEYS)
        if exeP is not None:
            _, errP = run_case(exeP, cs['case'], os.path.join(OUTD, '_%s_%s.P.txt' % (PKG, cs['name'])), cs['bn'])
            tp = trace(errP)
        expB, expB2, expQ2 = expect_qt(cs['m'], cs['bn'], cs['n'])
        nqmax = max(nq_range(cs['m'], cs['bn'], b) for b in range(cs['bn']))
        note = []
        if ver != 'OK':
            note.append('BYTE ' + ver)
        if tb['DC_MIS'] != 0:
            note.append('GM_MISALIGNED %d' % tb['DC_MIS'])
        if tb['UB_IN'] != 0:
            note.append('UB_UBALIGN(in SmallDirect) %d' % tb['UB_IN'])
        if cs['hit'] and tb['UB_OPS'] == 0:
            note.append('UB 对齐检查未跑(UB_OPS=0)')
        if cs['hit']:
            if tb['SD_NQ'] != cs['m']:
                note.append('SD_NQ %d != m %d' % (tb['SD_NQ'], cs['m']))
            if tb['SD_OK'] != cs['bn']:
                note.append('SD_OK %d != bn %d' % (tb['SD_OK'], cs['bn']))
            if tb['FALLBACK'] != 0:
                note.append('FALLBACK x%d' % tb['FALLBACK'])
            if tb['QT_BATCH'] != expB or tb['QT_B2'] != expB2 or tb['QT_Q2'] != expQ2:
                note.append('QT (%d,%d,%d) != exp (%d,%d,%d)'
                            % (tb['QT_BATCH'], tb['QT_B2'], tb['QT_Q2'], expB, expB2, expQ2))
            if exeP is not None:
                if expQ2 > 0:
                    if not (tb['VEC'] < tp['VEC']):
                        note.append('VEC_B %d !< VEC_P %d（打包没省 op）' % (tb['VEC'], tp['VEC']))
                elif qtmax_of(cs['n']) == 1 or nqmax == 1:
                    if tb['VEC'] != tp['VEC']:
                        note.append('VEC_B %d != VEC_P %d（qtMax==1 或 nq==1 应逐 op 退化）'
                                    % (tb['VEC'], tp['VEC']))
        else:
            if tb['SD_NQ'] != 0 or tb['FALLBACK'] == 0:
                note.append('应全核 fail-closed 却 SD_NQ=%d FALLBACK=%d' % (tb['SD_NQ'], tb['FALLBACK']))
            if tb['QT_Q2'] != 0:
                note.append('回退路径竟然有 QT_Q2=%d' % tb['QT_Q2'])
        if rawB is not None:
            tk = rawB.split()
            h0 = int(tk[0])
            if h0 != cs['m'] * cs['k']:
                note.append('表头 %d != m*k %d' % (h0, cs['m'] * cs['k']))
            body = tk[1:]
            if len(body) != 2 * cs['m'] * cs['k']:
                note.append('body %d != 2*m*k %d' % (len(body), 2 * cs['m'] * cs['k']))
            if b'424242' in body:
                note.append('未写哨兵 424242 x%d' % body.count(b'424242'))
            e = cs['m'] * cs['k']
            ob0 = [x for x in body[:e] if (int(x) >= cs['m'] or int(x) < -1)]
            ob1 = [x for x in body[e:] if (int(x) >= cs['n'] or int(x) < -1)]
            if ob0:
                note.append('row0 越界 %r' % ob0[:3])
            if ob1:
                note.append('row1 越界 %r' % ob1[:3])
        else:
            note.append('CRASH')
        ok = not note
        fails += 0 if ok else 1
        print('  %-24s %5d %5d %2d %3d %3d %4d %-6s %6d %6d %6d %6d %6d %6d %6d %6d %5d %6d  %s' % (
            cs['name'], cs['n'], cs['m'], cs['d'], cs['k'], cs['bn'], nqmax, ver,
            tb['SD_OK'], tb['SD_NQ'], tb['QT_Q2'], expQ2, tp['VEC'], tb['VEC'],
            tp['SDV'], tb['SDV'], tb['UB_IN'], tb['DC_MIS'],
            'OK' if ok else ('<<< ' + '; '.join(note))))
        if VERBOSE and not ok:
            print('    A stderr: %s' % errA.strip()[:400])
            print('    B stderr: %s' % errB.strip()[:400])

    print('  ' + '-' * 146)
    print('  %d 条用例，%d 条失败' % (len(CASES), fails))
    print('RESULT: %s' % ('PASS' if fails == 0 else 'FAIL'))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
