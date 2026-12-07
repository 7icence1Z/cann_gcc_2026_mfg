# -*- coding: utf-8 -*-
"""[v1943-us4-bd8] `blockDim=8` 拓扑 × `RadiusSmallDirect` 容量翻倍 —— 专用门禁。

## 为什么必须有这一道（两条互不重叠的理由）

① **常设五门对 `RadiusSmallDirect` 零覆盖**：`build/research/2dtile/drv.cpp` L91 写的是
   `RadiusRunRange<DD, FP16>(a);` —— 第三参 `SMALL_US` 取默认值 `false`
   ⇒ `if constexpr (SMALL_US)` 那段被丢弃 ⇒ `RadiusSmallDirect` 在五门里**从不实例化**。
   而判题机上 µs 四格（c1/c2/c7/c8）跑的恰恰是 `SMALL_US == true`。本脚本编 T 列补这一刀。
② **五门全跑 `bn=1`（`v1032_pc` 是 40）**，本包唯一变量是 host 的 `cap 20 → 8`
   ⇒ `bn=8` 下的拓扑（每核查询数 4→10、c8 最多 64）五门一条都测不到。本脚本把 `bn` 显式设成 8。

三列（同一份 kernel）：

    REF = 不定义 `RADIUS_HAVE_VEC`              ⇒ 逐查询标量链（出厂路径，语义 oracle）
    B   = 定义 `RADIUS_HAVE_VEC`，`SMALL_US=false` ⇒ 父包行为（向量臂 + cells 臂）
    T   = 定义 `RADIUS_HAVE_VEC`，`SMALL_US=true`  ⇒ 本包的 `RadiusSmallDirect`（µs 档真身）

判据（**预登记**，跑之前写死）：

  P1 `REF == B == T` 逐字节，每个用例 × 每个 bn。
  P2 机制真跑：T 列 `hit == 非空核数`、`decl == 0`（`decl-*` 反例除外）。
     本包入口闸变成 `nq<=64 ∧ nq*kk<=2048`，加上 `n∈[64,2048] ∧ k∈(0,64] ∧ k%8==0 ∧ bx<=1 ∧ r>0`
     与 p0/p1 的 32 B 对齐闸 —— 任何一条不满足都会静默 decline ⇒ 全绿 + 零信息。
  P3 32 B 对齐 + `uEnd`：从源码解析 UB 偏移表，逐条验 `% 32 == 0`；张量基址 `% 256 == 0`；
     `uEnd <= 188 KB`；再逐用例验 `rowOff*4 % 32`、`kk*4 % 32`、`tot*8 % 32`、`n <= NB`。
  P4 源码结构（防回退到「GatherMask 直接落输出行」）：见 `static_checks`。
  P5 覆盖率自证：用 numpy 独立算每个用例的命中数 `h`，断言
     ① 有 `h == 0` 的格；② 有 `1 <= h < k` 的格（稀疏，尾部 -1 靠预填）；
     ③ 有 `h > k` 的格（超稠密，旧实现会在这里写穿下一行）；④ `k = 8/16/32/64` 全覆盖；
     ⑤ `D = 2/3` 全覆盖；⑥ `FP16/FP32` 全覆盖；⑦ `ignSame = 0/1` 全覆盖；⑧ `n = 64` 与 `n = 2048` 边界。
  P6 负向对照：T 列 `Duplicate(tmp0,-1,kk)` → `-2`，稀疏格必须不同、满槽格必须相同。
  P7 每核负载自证：`Σnq == m`，并打印每核 nq（AGENTS §9 ⑳）。
  P8 **容量门 / UB 布局一致性**（本包唯一变量的静态证据）：
     源码里 `nq > 64` 与 `nq * kk > 2048` 各恰好 1 处；`oO1I-oO0I == 8192`、`oO0-oO1I == 8192`、
     `oO1-oO0 == 16384`、`uEnd-oO1 == 16384`；四个输出张量声明长度都是 2048。

## 已知边界（不许当证据用）

* 这是**语义**对拍，**不是**时间读数。判题耗时一律 `[UNVERIFIED]`。
* 桩里的 `GatherMask` 只写 `w` 个元素 ⇒ 模拟不了真机"按 8 lane / 32 B 粒度落盘"，
  也**不能**证 `Adds(...,0,2048)` 写满 16 KB 时真机不越界（`uEnd` 静态约束只保证布局不重叠）。
* `drv.cpp` 走的是**快路**（写守卫全开、单段），`s0/s1` 慢路（`out` 基址非 64 B 对齐时
  每核 `nq` 可能多 1~2 条）本地不覆盖 —— 已在 `NOTES.md` 盲点里记 `[UNVERIFIED]`。

用法：
    python -X utf8 -B build/v1943_bd8/test_v1943.py [包名，默认 v1943-us4-bd8] [bn ...]
"""

import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

import numpy as np

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
assert os.path.isfile(AB), AB

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1943-us4-bd8'
BNS = [int(a) for a in argv[1:]] or [8, 20]
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# =====================================================================
# 0. 用例矩阵（**自造坐标**，不靠 `ab2dt.cloud` 的随机云）
#    `ab2dt.cloud` 是 0.5 格点云 ⇒ 命中数不可控（AGENTS §0.8 第 5 条：三密度在该云上没梯度）。
#    这里每种形态都构造成**可解析**的，`h` 由下面的 numpy 独立算一遍再断言。
# =====================================================================

def pat_line(n, d):
    """稀疏线：x[j]=(j,0,..)，查询在 x[i] 旁 0.32 处 ⇒ h = 1 每查询（k>=8 时必然 h < k）。"""
    x = np.zeros((n, d), np.float32)
    x[:, 0] = np.arange(n, dtype=np.float32)
    return x


def pat_line_y(m, d):
    y = np.zeros((m, d), np.float32)
    y[:, 0] = np.arange(m, dtype=np.float32) + np.float32(0.125)
    y[:, 1] = np.float32(0.25)
    return y


def pat_allhit(n, d):
    """超稠密：全部点落在 0.125 格点上、坐标 ≤ 1.875（fp16 精确可表示），
    查询放在 (0.5,...) ⇒ r=100 时 **每个点都是命中** ⇒ h = n ≫ k（触发旧的写穿）。"""
    x = np.zeros((n, d), np.float32)
    j = np.arange(n, dtype=np.int64)
    x[:, 0] = (j % 16).astype(np.float32) * np.float32(0.125)
    if d >= 2:
        x[:, 1] = ((j // 16) % 16).astype(np.float32) * np.float32(0.125)
    if d >= 3:
        x[:, 2] = ((j // 256) % 16).astype(np.float32) * np.float32(0.125)
    return x


def pat_nohit(n, d):
    """零命中：点全在原点附近，查询挪到 +1000 ⇒ h = 0（尾部 64 槽全 -1）。"""
    x = np.zeros((n, d), np.float32)
    return x


def pat_grid(n, d, seed):
    """中密度：0.5 格点小盒（half=4）+ r 调过 ⇒ h 落在 1..n 中间段，和 k 有交叉。"""
    rng = np.random.default_rng(seed)
    return (rng.integers(-4, 5, size=(n, d)) * 0.5).astype(np.float32)


# name, builder-x, builder-y, n, m, d, k, r, dtype, ignSame, by
#   builder_y=None ⇒ y 由 builder_x 的配方另给（line/nohit 的 y 与 x 不同分布）
CASES = [
    # name, builder-x, builder-y, n, m, d, k, r, dtype, ignSame, by, bx
    # ---- 稀疏 h<k：(x 线 + 偏移查询) ----
    ('sp-line-d2-k8',        'line',   128,  8, 2,  8, 0.5,   'f32', 0, 1, 1),
    ('sp-line-d3-k16',       'line',   128,  8, 3, 16, 0.5,   'f32', 0, 1, 1),
    ('sp-line-d2-k32-f16',   'line',   128,  8, 2, 32, 0.5,   'f16', 0, 1, 1),
    ('sp-line-d3-k64-f16',   'line',   256,  8, 3, 64, 0.5,   'f16', 0, 1, 1),
    # ---- 超稠密 h>k（旧实现写穿下一行的地方）----
    ('dn-all-d2-k8',         'allhit',  64,  8, 2,  8, 100.0, 'f32', 0, 1, 1),
    ('dn-all-d3-k16',        'allhit',  64,  8, 3, 16, 100.0, 'f32', 0, 1, 1),
    ('dn-all-d2-k32-f16',    'allhit',  64,  8, 2, 32, 100.0, 'f16', 0, 1, 1),
    ('dn-all-d3-k64-f16',    'allhit',2048,  8, 3, 64, 100.0, 'f16', 0, 1, 1),
    ('dn-all-d2-k64-n2048',  'allhit',2048, 16, 2, 64, 100.0, 'f32', 0, 1, 1),
    # ---- 零命中 h==0 ----
    ('zh-d2-k8',             'nohit', 128,  8, 2,  8, 0.5,   'f32', 0, 1, 1),
    ('zh-d3-k16-f16',        'nohit', 128,  8, 3, 16, 0.5,   'f16', 0, 1, 1),
    # ---- 中密度（h 与 k 交叉）----
    ('mx-grid-d2-k32',       'grid',  1024, 16, 2, 32, 0.5,   'f32', 0, 1, 1),
    ('mx-grid-d3-k16-f16',   'grid',  1024, 16, 3, 16, 0.5,   'f16', 0, 1, 1),
    # ---- ignSame = 1（y 与 x 同一份点集）----
    ('ign-dn-d2-k8',         'sameall', 64, 64, 2,  8, 100.0, 'f32', 1, 1, 1),
    ('ign-dn-d3-k16',        'sameall', 64, 64, 3, 16, 100.0, 'f32', 1, 1, 1),
    ('ign-sp-d2-k16',        'sameline',128,128, 2, 16, 1.2,  'f32', 1, 1, 1),
    ('ign-sp-d2-k32-f16',    'sameline',128,128, 2, 32, 1.2,  'f16', 1, 1, 1),
    ('ign-zh-d3-k8-f16',     'sameline', 64, 64, 3,  8, 0.4,  'f16', 1, 1, 1),
    # ---- 入口闸反例：n=32 < 64 ⇒ 必须 decline，且输出仍与标量链逐字节相同 ----
    ('decl-n32-k8',          'line',    32,  8, 2,  8, 0.5,   'f32', 0, 1, 1),
    # =====================================================================
    # [v1943] 判题形状 / 8 核拓扑专项（bn=8 时每核 nq 与容量见 P7/P8）
    # =====================================================================
    # ---- c1 / c7 判题形状：m=75、k=32、D=3、单批（bn=8 ⇒ 每核 9~10 条，旧 16 限刚好够）----
    ('c1-judge-m75-k32-d3',      'grid', 2048, 75, 3, 32, 0.5, 'f32', 0, 1, 1),
    ('c7-judge-m75-k32-d3-f16',  'grid', 2048, 75, 3, 32, 0.5, 'f16', 0, 1, 1),
    # ---- c8 候选范围：bx==1 ∧ by==4、fp16、D=2（m 从 64 到 511；nq 最大 64）----
    ('c8-m64-k8-by4',       'grid', 1024,  64, 2,  8, 0.5, 'f16', 0, 4, 1),
    ('c8-m64-k16-by4',      'grid', 1024,  64, 2, 16, 0.5, 'f16', 0, 4, 1),
    ('c8-m64-k32-by4',      'grid', 1024,  64, 2, 32, 0.5, 'f16', 0, 4, 1),
    ('c8-m128-k8-by4',      'grid', 1024, 128, 2,  8, 0.5, 'f16', 0, 4, 1),
    ('c8-m128-k16-by4',     'grid', 1024, 128, 2, 16, 0.5, 'f16', 0, 4, 1),
    ('c8-m128-k32-by4',     'grid', 1024, 128, 2, 32, 0.5, 'f16', 0, 4, 1),
    ('c8-m256-k8-by4',      'grid', 1024, 256, 2,  8, 0.5, 'f16', 0, 4, 1),
    ('c8-m256-k16-by4',     'grid', 1024, 256, 2, 16, 0.5, 'f16', 0, 4, 1),
    ('c8-m256-k32-by4',     'grid', 1024, 256, 2, 32, 0.5, 'f16', 0, 4, 1),
    # m=511 / k=32 ⇒ bn=8 时每核 63~64 条、tot = 64*32 = **2048 恰好顶满新容量**
    ('c8-m511-k8-by4',      'grid', 1024, 511, 2,  8, 0.5, 'f16', 0, 4, 1),
    ('c8-m511-k16-by4',     'grid', 1024, 511, 2, 16, 0.5, 'f16', 0, 4, 1),
    ('c8-m511-k32-by4',     'grid', 2048, 511, 2, 32, 0.5, 'f16', 0, 4, 1),
    # ---- 容量闸反例：k=64 ∧ nq=64 ⇒ nq*kk=4096 > 2048 ⇒ 必须**整核 decline**，
    #      输出仍与标量链逐字节相同（fail-closed 的语义证据）----
    ('decl-c8-m511-k64-cap', 'grid', 1024, 511, 2, 64, 0.5, 'f16', 0, 1, 1),
    # ---- c2 判题形状：bx=4 ∧ by=4、fp32、D=2（bx>1 ⇒ `RadiusSmallDirect` 必 decline，
    #      只验「8 核拓扑下 seg 臂 == 标量链」；本包不碰 seg 路）----
    ('decl-c2-bx4-by4-f32',  'grid', 2048, 256, 2, 32, 0.5, 'f32', 0, 4, 4),
]


def build_case(name, pat, n, m, d, k, r, dt, ign, by, bx=1):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11
    if pat == 'line':
        x, y = pat_line(n, d), pat_line_y(m, d)
    elif pat == 'nohit':
        x = pat_nohit(n, d)
        y = np.full((m, d), np.float32(1000.0), np.float32)
    elif pat == 'allhit':
        x = pat_allhit(n, d)
        y = np.full((m, d), np.float32(0.5), np.float32)
    elif pat == 'grid':
        x, y = pat_grid(n, d, seed), pat_grid(m, d, seed + 1)
    elif pat == 'sameall':
        x = pat_allhit(n, d)
        y = x.copy()
    elif pat == 'sameline':
        x = pat_line(n, d)
        y = x.copy()
    else:
        raise SystemExit('未知形态 %r' % pat)
    assert x.shape == (n, d) and y.shape == (m, d), (name, x.shape, y.shape)
    px = [int(round(n * i / bx)) for i in range(bx + 1)]   # [v1943] bx>1（c2 形状）
    py = [int(round(m * i / by)) for i in range(by + 1)]
    c = REF._mk_case(x, y, r, k, px, py, ignore_same=ign, dtype=dt)
    return c


def hit_stats(c):
    """独立算命中数：逐维 float32 顺序累加（与内核 `Adds/Mul/Add` 同序），
    fp16 先做一次 dtype 往返（内核读到的就是 fp16 位型）。"""
    x, y = np.asarray(c.x), np.asarray(c.y)
    if c.dtype == 'f16':
        x = x.astype(np.float16).astype(np.float32)
        y = y.astype(np.float16).astype(np.float32)
    n, d = x.shape
    m = y.shape[0]
    acc = np.zeros((m, n), np.float32)
    for dd in range(d):
        t = (x[None, :, dd] - y[:, None, dd]).astype(np.float32)
        acc = (acc + (t * t).astype(np.float32)).astype(np.float32)
    r2 = np.float32(c.r) * np.float32(c.r)
    hit = acc <= r2
    if c.ignore_same:
        for i in range(m):
            if 0 <= i < n:
                hit[i, i] = False
    h = hit.sum(axis=1)
    return int(h.max()), int(h.min()), float(h.mean())


def core_split(m, bn):
    return [(m * b // bn, m * (b + 1) // bn) for b in range(bn)]


def expect_counts(m, bn, n, k, r, bx=1):
    """`hit`/`decl` 的**预登记**期望值（与内核入口闸逐条对应）。

    [v1943] 与父包的两处差别：
      * `nqmax <= 16` → `nqmax <= 64 ∧ nqmax*k <= 2048`（输出槽缓冲翻倍后的新容量）；
      * 追加 `bx <= 1` —— 内核闸是 `(!a.seg) || (a.bx == 1)`，`bx > 1` 的格（c2）恒 decline。
    """
    segs = [(a, b) for a, b in core_split(m, bn) if a < b]
    nqmax = max((b - a) for a, b in segs) if segs else 0
    alive = (bx <= 1 and n >= 64 and n <= 2048 and 0 < k <= 64 and (k % 8) == 0
             and r > 0.0 and nqmax <= 64 and nqmax * k <= 2048)
    return (len(segs), 0, nqmax, True) if alive else (0, max(1, len(segs)), nqmax, False)


# =====================================================================
# 1. 拼 TU（三列 + 插桩）
# =====================================================================
INSERT = '''
// [v1943] 本脚本私有的插桩：只数 `RadiusSmallDirect` 的进入次数，不改任何语义。
static long long v1943_hit  = 0;
static long long v1943_decl = 0;
#include <cstdlib>
#include <malloc.h>
#include <new>
template <class T> struct V1943Al64 {
    typedef T value_type;
    V1943Al64() = default;
    template <class U> V1943Al64(const V1943Al64<U> &) {}
    T *allocate(std::size_t n) {
        void *p = _aligned_malloc(n * sizeof(T) + 64, 64);
        if (!p) { throw std::bad_alloc(); }
        return (T *)p;
    }
    void deallocate(T *p, std::size_t) { _aligned_free(p); }
};
template <class A, class B> bool operator==(const V1943Al64<A> &, const V1943Al64<B> &) { return true; }
template <class A, class B> bool operator!=(const V1943Al64<A> &, const V1943Al64<B> &) { return false; }
'''

CALL = '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CALL_X = ('        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1))'
          ' { ++v1943_hit; return; } ++v1943_decl;')

DRV_ALLOC = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_ALLOC_X = ('    std::vector<int64_t, V1943Al64<int64_t> > big((size_t)(2 * E + 2 * PAD), 424242);')
DRV_ST3 = ('    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",\n'
           '            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);')
DRV_ST3_X = DRV_ST3 + ('\n    fprintf(stderr, "V1943 hit=%lld decl=%lld\\n", v1943_hit, v1943_decl);')


def compose(col, corrupt=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)

    # (a) 机制插桩：进入 SmallDirect 就 +1（T 列才有意义；REF/B 列里恒 0）
    if core.count(CALL) != 1:
        raise SystemExit('内核里 SmallDirect 调用点不是恰好 1 处（%d）⇒ 源码结构变了' % core.count(CALL))
    core = core.replace(CALL, CALL_X)
    # (a2) P6 负向对照列：把 o0 那份 -1 预填改成 -2。
    #      ⇒ 稀疏用例（h < k，尾部 [h, kk) 真有空格）**必须**比对出差异，
    #        超稠密用例（h >= k，没有空格）**必须**仍然相同。
    #      这条同时证明「对拍器有分辨力」和「稀疏用例真的覆盖了尾部 -1」。
    if corrupt:
        tgt = 'Duplicate(tmp0, (int32_t)-1, kki)'
        if core.count(tgt) != 1:
            raise SystemExit('负向对照的锚点不是恰好 1 处（%d）' % core.count(tgt))
        core = core.replace(tgt, 'Duplicate(tmp0, (int32_t)-2, kki)')
    # (b) 驱动：o0 的 32 B 对齐闸必须真的过 —— `std::vector` 只保证 16 B，
    #     `p0 = big.data() + 64` 一旦是 16 mod 32 就会**静默 decline**（本脚本要能区分这件事）。
    if drv.count(DRV_ALLOC) != 1:
        raise SystemExit('驱动里 big 的分配行不是恰好 1 处（%d）' % drv.count(DRV_ALLOC))
    drv = drv.replace(DRV_ALLOC, DRV_ALLOC_X)
    if drv.count(DRV_ST3) != 1:
        raise SystemExit('驱动里 ST3 打印点不是恰好 1 处（%d）' % drv.count(DRV_ST3))
    drv = drv.replace(DRV_ST3, DRV_ST3_X)
    # (c) T / NEG 列把 1 参包装换成 3 参（不动内核、不动冻结脚本）
    if col in ('T', 'NEG'):
        old = '        RadiusRunRange<DD, FP16>(a);'
        if drv.count(old) != 1:
            raise SystemExit('驱动里 1 参调用不是恰好 1 处（%d）' % drv.count(old))
        drv = drv.replace(old, '        RadiusRunRange<DD, FP16, true>(a);')

    parts = [
        '// 自动生成，勿手改（build/v1943_novs/test_v1943.py）  %s  col=%s' % (PKG, col),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        INSERT,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if col != 'REF' else '// REF 列：标量链（不定义 RADIUS_HAVE_VEC）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, col))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, col))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, col))
    log('  编译 OK: %s_%s.exe' % (PKG, col))
    return exe, tu


# =====================================================================
# 2. P3 / P4：源码静态检查（32 B 对齐 + 结构防回退）
# =====================================================================
def eval_offsets(src):
    """解析 `constexpr uint32_t oXX = ...;` 并求值（只允许已定义名 + 十进制 + `u` 后缀）。"""
    env, order = {}, []
    for m in re.finditer(r'constexpr uint32_t\s+(o\w+|uEnd)\s*=\s*([^;]+);', src):
        nm, expr = m.group(1), m.group(2).strip()
        expr = re.sub(r'(\d+)[uU]\b', r'\1', expr)
        env[nm] = eval(expr, {'__builtins__': {}}, dict(env))  # noqa: S307 - 受控表达式
        order.append(nm)
    return env, order


def static_checks(src, cases):
    log('')
    log('== P3 32 B 对齐（从源码解析 UB 偏移表；`RadiusSmallDirect` 段内）==')
    i0 = src.index('bool RadiusSmallDirect(const RadiusCoreArgs')
    i1 = src.index('// 5. 整核统一 2 条 Cast')
    body = src[i0:i1]
    env, order = eval_offsets(body)
    log('  偏移表 %d 项：%s' % (len(env), ', '.join('%s=%d' % (k, env[k]) for k in order)))
    bad = 0
    for k in order:
        if env[k] % 32:
            log('  E %-5s = %d 非 32 B 对齐' % (k, env[k])); bad += 1
    for k in ('oD2', 'oTT', 'oIX', 'oO0I', 'oO1I', 'oO0', 'oO1', 'oRAW', 'oRAWH'):
        if k in env and env[k] % 256:
            log('  E %-5s = %d 非 256 B 对齐（作张量基址必须 256 B）' % (k, env[k])); bad += 1
    uend = env.get('uEnd', env.get('oO1', 0) + 16384)
    log('  uEnd = %d B = %.2f KB  (<= 188 KB: %s)' % (uend, uend / 1024.0, uend <= 188 * 1024))
    if uend > 188 * 1024:
        bad += 1
    # 逐用例
    for (name, pat, n, m, d, k, r, dt, ign, by, bx) in cases:
        for bn in BNS:
            segs = [(a, b) for a, b in core_split(m, bn) if a < b]
            for (qs0, qs1) in segs:
                nq = qs1 - qs0
                for q in range(nq):
                    rowOff = q * k
                    if (rowOff * 4) % 32:
                        log('  E %s bn=%d q=%d rowOff*4=%d 非 32 B' % (name, bn, q, rowOff * 4)); bad += 1
                if (k * 4) % 32:
                    log('  E %s k=%d k*4 非 32 B' % (name, k)); bad += 1
                if (nq * k * 8) % 32:
                    log('  E %s bn=%d tot*8 非 32 B' % (name, bn)); bad += 1
                if n > 2048:
                    log('  E %s n=%d > NB=2048（tmp 容量不足）' % (name, n)); bad += 1
                # [v1943] 容量闸：只对"设计上应该进臂"的格断言（decl-* 反例故意超容量）
                if expect_counts(m, bn, n, k, r, bx)[3] and (nq > 64 or nq * k > 2048):
                    log('  E %s bn=%d nq=%d nq*k=%d 超新容量 2048' % (name, bn, nq, nq * k)); bad += 1
    log('  ⇒ %s（%d 处）' % ('PASS' if bad == 0 else 'FAIL', bad))

    log('')
    log('== P8 容量门 / UB 布局一致性（本包唯一变量的静态证据）==')
    bad8 = 0

    def need8(cond, msg):
        nonlocal bad8
        if not cond:
            log('  E ' + msg); bad8 += 1

    need8(body.count('nq > 64') == 1, '源码缺 `nq > 64`（或不是恰好 1 处）')
    need8(body.count('nq * kk > 2048') == 1, '源码缺 `nq * kk > 2048`（或不是恰好 1 处）')
    need8(body.count('nq > 16') == 0, '旧的 `nq > 16` 还在')
    need8(env.get('oO1I', 0) - env.get('oO0I', 0) == 8192, 'oO1I-oO0I != 8192（o0i 不是 2048 int32）')
    need8(env.get('oO0', 0) - env.get('oO1I', 0) == 8192, 'oO0-oO1I != 8192（o1i 不是 2048 int32）')
    need8(env.get('oO1', 0) - env.get('oO0', 0) == 16384, 'oO1-oO0 != 16384（o0l 不是 2048 int64）')
    need8(uend - env.get('oO1', 0) == 16384, 'uEnd-oO1 != 16384（o1l 不是 2048 int64）')
    for nm, ty, off in (('o0i', 'int32_t', 'oO0I'), ('o1i', 'int32_t', 'oO1I'),
                        ('o0l', 'int64_t', 'oO0'), ('o1l', 'int64_t', 'oO1')):
        pat = re.compile(r'LocalTensor<%s>\s+%s\s*\(\s*TPosition::VECCALC\s*,\s*%s\s*,\s*2048u\s*\)'
                         % (ty, nm, off))
        need8(pat.search(body) is not None, '张量声明不是 `%s(%s, 2048u)`' % (nm, off))
    log('  ⇒ %s（%d 处）' % ('PASS' if bad8 == 0 else 'FAIL', bad8))
    bad += bad8

    log('')
    log('== P4 源码结构（防回退到"GatherMask 直接落输出行"）==')
    bad4 = 0

    def need(cond, msg):
        nonlocal bad4
        if not cond:
            log('  E ' + msg); bad4 += 1

    loop = src[src.index('    // 4. 正序逐查询'):src.index('    // 5. 整核统一 2 条 Cast')]
    need('GatherMask(o1i[' not in loop, '循环里仍出现 `GatherMask(o1i[`（会写穿下一行）')
    need('GatherMask(o0i[' not in loop, '循环里仍出现 `GatherMask(o0i[`')
    need(loop.count('(int64_t)selv') == 0, '循环里仍在标量读 selv（V→S 没删干净）')
    need('wr8' not in loop, '循环里仍有 wr8 对齐夹缝逻辑')
    need('const int32_t wr' not in loop, '循环里仍有 wr = min(selv, kk) 的夹缝逻辑')
    need(loop.count('PipeBarrier<PIPE_ALL>') == 2,
         '循环里 PIPE_ALL 不是恰好 2 道（实为 %d）' % loop.count('PipeBarrier<PIPE_ALL>'))
    ig = loop[loop.index('if (a.ignSame'):loop.index('if (a.ignSame') + 320]
    need(ig.count('PipeBarrier<PIPE_ALL>') == 2, 'PIPE_ALL 没有全部落在 `if (a.ignSame` 分支里')
    need(loop.count('d2.SetValue(') == 1 and loop.count('o0i.SetValue') == 0
         and loop.count('o1i.SetValue') == 0,
         '循环里仍有逐槽 SetValue（d2=%d o0i=%d o1i=%d，注释里的不算）'
         % (loop.count('d2.SetValue('), loop.count('o0i.SetValue'), loop.count('o1i.SetValue')))
    need('Duplicate(qq, (int32_t)qs0, nvu)' in loop, '缺 `Duplicate(qq, qs0, nvu)` 预置')
    need('Adds(qq, qq, (int32_t)1, nvu)' in loop, '缺 `Adds(qq, qq, 1, nvu)` 递推')
    need('GatherMask(tmp1, ixi,' in loop, '缺 `GatherMask(tmp1, ixi, ...)`')
    need('GatherMask(tmp0, qq,' in loop, '缺 `GatherMask(tmp0, qq, ...)`')
    need('Adds(o1i[rowOff], tmp1, (int32_t)0, kki)' in loop, '缺 o1 行的定长向量写回')
    need('Adds(o0i[rowOff], tmp0, (int32_t)0, kki)' in loop, '缺 o0 行的定长向量写回')
    need('Duplicate(tmp0, (int32_t)-1, kki)' in loop, '缺 tmp0 的 -1 预填')
    need('Duplicate(tmp1, (int32_t)-1, kki)' in loop, '缺 tmp1 的 -1 预填')
    log('  ⇒ %s（%d 处）' % ('PASS' if bad4 == 0 else 'FAIL', bad4))
    return bad + bad4


# =====================================================================
# 3. 主流程
# =====================================================================
def parse_cnt(err):
    m = re.search(r'V1943 hit=(\d+) decl=(\d+)', err or '')
    return (int(m.group(1)), int(m.group(2))) if m else (-1, -1)


def main():
    log('=' * 100)
    log('[v1943-us4-bd8] host `cap 20→8` × `RadiusSmallDirect` 容量 1024→2048 —— 四列逐字节对拍（bn=8 拓扑）')
    log('=' * 100)
    with io.open(KERNEL, 'rb') as f:
        raw = f.read()
    import hashlib
    log('  包=%s  %d B  crlf=%d  md5=%s' % (PKG, len(raw), raw.count(b'\r\n'),
                                           hashlib.md5(raw).hexdigest().upper()))
    src = raw.decode('utf-8', 'replace')

    bad = static_checks(src, CASES)

    log('')
    log('== 编译四列（REF=标量链 / B=SMALL_US=false / T=SMALL_US=true / NEG=T 故意写坏尾部 -1）==')
    exREf, _ = compose('REF')
    exB, _ = compose('B')
    exT, _ = compose('T')
    exNEG, _ = compose('NEG', corrupt=True)

    log('')
    log('== 用例矩阵（%d 条 × bn=%s）=='
        % (len(CASES), ','.join(str(b) for b in BNS)))
    log('  %-24s %6s %5s %2s %3s %6s %5s %4s | %5s %5s %5s | %s'
        % ('用例', 'n', 'm', 'D', 'k', 'r', 'dt', 'ign', 'hmax', 'hmin', 'hmean', '判据'))
    cls = {'zero': 0, 'sparse': 0, 'dense': 0}
    axes = {'k': set(), 'd': set(), 'dt': set(), 'ign': set(), 'n': set()}
    sum_bad = 0
    ref1, hstat, cobj, alive_bn = {}, {}, {}, {}
    for (name, pat, n, m, d, k, r, dt, ign, by, bx) in CASES:
        c = build_case(name, pat, n, m, d, k, r, dt, ign, by, bx)
        cobj[name] = c
        hmax, hmin, hmean = hit_stats(c)
        hstat[name] = (hmax, hmin, k)
        alive_bn[name] = next((b for b in BNS if expect_counts(m, b, n, k, r, bx)[3]), None)
        tag = []
        if hmax == 0:
            tag.append('zero'); cls['zero'] += 1
        if 1 <= hmax < k:
            tag.append('sparse'); cls['sparse'] += 1
        if hmax > k:
            tag.append('dense'); cls['dense'] += 1
        axes['k'].add(k); axes['d'].add(d); axes['dt'].add(dt); axes['ign'].add(ign); axes['n'].add(n)
        if bx > 1:
            tag.append('bx%d' % bx)
        log('  %-24s %6d %5d %2d %3d %6g %5s %4d | %5d %5d %5.1f | %s'
            % (name, n, m, d, k, r, dt, ign, hmax, hmin, hmean, '/'.join(tag) or '-'))
        for bn in BNS:
            outs, thr = {}, {}
            for col, exe in (('REF', exREf), ('B', exB), ('T', exT)):
                o = os.path.join(OUTD, '%s.%s.bn%d.%s.txt' % (PKG, name, bn, col))
                res, err = ab.run(exe, c, o, bn)
                outs[col] = res
                thr[col] = parse_cnt(err)
            eh, ed, nqmax, alive = expect_counts(m, bn, n, k, r, bx)
            ok = (outs['REF'] is not None and outs['REF'] == outs['B'] == outs['T'])
            why = ''
            if not ok:
                sum_bad += 1
                if outs['REF'] is None:
                    why = ' REF 运行失败'
                else:
                    for a, b in (('REF', 'B'), ('B', 'T')):
                        if outs[a] is not None and outs[b] is not None and outs[a] != outs[b]:
                            lim = min(len(outs[a]), len(outs[b]))
                            p = next((t for t in range(lim) if outs[a][t] != outs[b][t]), lim)
                            why += ' %s!=%s@%d' % (a, b, p)
            hT, dT = thr['T']
            if bn == alive_bn.get(name):
                ref1[name] = outs['REF']
            if alive:
                if hT != eh or dT != 0:
                    sum_bad += 1
                    why += ' 机制未按预期触发(T hit=%d/%d decl=%d)' % (hT, eh, dT)
            else:
                if hT != 0 or dT < 1:
                    sum_bad += 1
                    why += ' 入口闸应 decline 但 hit=%d decl=%d' % (hT, dT)
            log('    bn=%-2d REF==B==T:%-5s bytes=%-6s T(hit/decl)=%d/%d 期望=%d/%d nq_max=%d%s'
                % (bn, ok, (len(outs['T']) if outs['T'] is not None else '-'),
                   hT, dT, eh, ed, nqmax, why))

    log('')
    log('== P5 覆盖率自证（numpy 独立算 h）==')
    log('  形态计数: zero=%d sparse=%d dense=%d' % (cls['zero'], cls['sparse'], cls['dense']))
    log('  轴: k=%s  D=%s  dtype=%s  ignSame=%s  n=%s'
        % (sorted(axes['k']), sorted(axes['d']), sorted(axes['dt']),
           sorted(axes['ign']), sorted(axes['n'])))
    cov = 0
    for cond, msg in (
            (cls['zero'] >= 1, '缺 h==0 的格'),
            (cls['sparse'] >= 1, '缺 1<=h<k 的格'),
            (cls['dense'] >= 1, '缺 h>k 的格（旧实现写穿处）'),
            (axes['k'] == {8, 16, 32, 64}, 'k 没覆盖 8/16/32/64'),
            (axes['d'] == {2, 3}, 'D 没覆盖 2/3'),
            (axes['dt'] == {'f32', 'f16'}, 'dtype 没覆盖 f32/f16'),
            (axes['ign'] == {0, 1}, 'ignSame 没覆盖 0/1'),
            (64 in axes['n'] and 2048 in axes['n'], 'n 没覆盖 64 / 2048 边界')):
        if not cond:
            log('  E ' + msg); cov += 1
    log('  ⇒ %s（%d 处）' % ('PASS' if cov == 0 else 'FAIL', cov))
    bad += cov

    log('')
    log('== P6 负向对照（对拍器有分辨力 + 稀疏格真的覆盖了尾部 `-1`）==')
    log('  做法：把 T 列 o0 那份 `Duplicate(tmp0, -1, kk)` 改成 `-2` 再编一次（NEG 列）。')
    log('  口径：在**该用例最先满足入口闸的那个 bn** 上跑（机制真跑的最小 bn）；bn=1/20 下 `nq` 超容量的格会退化成 decline，故 bn=8 才是真身。')
    log('  预登记：`hmax < k`（尾部 [h,kk) 真有空格）⇒ NEG **必须**与 REF 不同；')
    log('          `hmin >= k`（kk 槽全被命中填满）⇒ NEG **必须**与 REF 相同。')
    log('  %-24s %6s %6s %-5s %-5s %-5s %s'
        % ('用例', 'hmax', 'hmin', 'k', 'bn', '期望', '实测'))
    p6 = 0
    n_dif = n_sam = 0
    skipped = []
    for (name, pat, n, m, d, k, r, dt, ign, by, bx) in CASES:
        hmax, hmin, _ = hstat[name]
        if hmax < k:
            want = 'diﬀ'
        elif hmin >= k:
            want = 'same'
        else:
            continue
        bn6 = alive_bn.get(name)
        if bn6 is None:
            # 设计上必然 decline 的格（`decl-*`）：没有"机制真跑"的 bn，跳过对照
            log('  %-24s %6d %6d %3d %-5s %-5s %-5s %s'
                % (name, hmax, hmin, k, '-', want, '-', 'skip（设计上必然 decline）'))
            skipped.append(name)
            continue
        if ref1.get(name) is None:
            log('  E %s 缺 REF 读数' % name); p6 += 1; continue
        o = os.path.join(OUTD, '%s.%s.bn%d.NEG.txt' % (PKG, name, bn6))
        res, _ = ab.run(exNEG, cobj[name], o, bn6)
        got = 'diﬀ' if (res is not None and res != ref1[name]) else 'same'
        ok = (got == want)
        if want == 'diﬀ':
            n_dif += 1
        else:
            n_sam += 1
        if not ok:
            p6 += 1
        log('  %-24s %6d %6d %3d %-5d %-5s %-5s %s'
            % (name, hmax, hmin, k, bn6, want, got, 'ok' if ok else 'E 不符'))
    if n_dif == 0 or n_sam == 0:
        log('  E 两侧对照没有都覆盖到（diﬀ=%d same=%d）' % (n_dif, n_sam)); p6 += 1
    if not skipped or not all(x.startswith('decl') for x in skipped):
        log('  E 被跳过的格里有非 `decl-*` 的（%s）' % skipped); p6 += 1
    log('  ⇒ %s（%d 处；diﬀ %d 例 / same %d 例 / skip %d 例）'
        % ('PASS' if p6 == 0 else 'FAIL', p6, n_dif, n_sam, len(skipped)))
    bad += p6

    log('')
    log('== P7 每核负载自证（AGENTS §9 ⑳：依赖「每核查询数」的分支必须报 每核 ok=0/1 + Σnq == m）==')
    log('  口径：`hit == 非空核数` 就是「全部核 ok=1」；下面另把 Σnq 与 每核 nq 值域算清。')
    log('  %-6s %-4s %-6s %-14s %-6s %s' % ('m', 'bn', '非空核', '每核 nq', 'Σnq', 'Σnq==m'))
    p7 = 0
    seen = set()
    for (name, pat, n, m, d, k, r, dt, ign, by, bx) in CASES:
        for bn in BNS:
            if (m, bn) in seen:
                continue
            seen.add((m, bn))
            segs = [(a, b) for a, b in core_split(m, bn) if a < b]
            nqs = [b - a for a, b in segs]
            tot = sum(nqs)
            ok = (tot == m)
            if not ok:
                p7 += 1
            rng = '%d..%d' % (min(nqs), max(nqs)) if nqs else '-'
            log('  %-6d %-4d %-6d %-14s %-6d %s'
                % (m, bn, len(segs), rng, tot, 'ok' if ok else 'E 不等于 m'))
    if p7 == 0:
        log('  ⇒ PASS（0 处；%d 个 (m,bn) 组合的 Σnq 全部 == m）' % len(seen))
    else:
        log('  ⇒ FAIL（%d 处）' % p7)
    bad += p7

    log('')
    log('RESULT: %s   （%d 处问题）' % ('PASS' if bad == 0 else 'FAIL', bad))
    log('边界（老实说）：')
    log('  * 本脚本证的是**算法与写入序逐字节等价** + **机制真跑** + **32 B 对齐是常量结论**；')
    log('    它**不**给 µs，也**不能**证真机 `GatherMask` 尾部不按 8 lane 多写（见 NOTES.md [UNVERIFIED]）。')
    with io.open(os.path.join(HERE, 'test_v1943.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
