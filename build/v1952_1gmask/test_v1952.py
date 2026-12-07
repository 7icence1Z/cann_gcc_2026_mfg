# -*- coding: utf-8 -*-
""" [v1952-us4-1gmask] `SMALL_US == true` 专用门禁：`RadiusSmallDirect` 收尾改成
「仅 1 次 `GatherMask` + 32-lane 浮点魔数链」之后的逐字节对拍。

## 为什么必须有这一道（与 `build/v1930_novs/test_v1930.py` 同一个理由）

凭空口的五道门禁（`_suite_vec` / `_suite_cells` / `_suite_seg` / `_gate` / `v1032_pc`）
**全部**通过 1 参/2 参包装、以 `SMALL_US = false` 调进内核
（`RadiusRunRange<DD, FP16>(a)` 的第三参默认 `false`）⇒
它们只证明**默认实例**（= 父包行为）没变，对本包唯一改动的那个实例 **`SMALL_US == true`
（`RadiusSmallDirect`）零覆盖**。而判题机上 µs 四格（c1/c2/c7/c8）跑的恰恰是 `SMALL_US == true`
（`op_host/radius.cpp` L65：`SMALL_US = wide_axis ? 0 : 1`）。

本脚本补这一道：同一份 kernel 编**五列**，逐字节对拍。

    REF = 不定义 `RADIUS_HAVE_VEC`              ⇒ 逐查询标量链（出厂路径，语义 oracle）
    B   = 定义 `RADIUS_HAVE_VEC`，`SMALL_US=false` ⇒ 父包行为（向量臂 + cells 臂）
    T   = 定义 `RADIUS_HAVE_VEC`，`SMALL_US=true`  ⇒ 本包改写的 `RadiusSmallDirect`（µs 档真身）
    PAR = **父包 `v1930-us4-novs`** 的 kernel，同样 `SMALL_US=true` ⇒「2 次 GatherMask + Adds(qq)」基线
    NEG = T 列故意把尾部 `-1.0f` 预填改坏成 `-2.0f`   ⇒ 证明对拍器有分辨力

判据（**预登记**，跑之前就写死在这里）：

  P1 `REF == B == T == PAR` 逐字节，**每个用例 × 每个 bn**。
  P2 **机制真跑**：T 列 `RadiusSmallDirect` 进入并返回 `true` 的次数
     `hit == 该 (m, bn) 划分下的的命中核数`、`decl` 与之互补，PAR 列同口径。
     这一条是 §8.5 / §21 / §22 那三次"全绿但机制没跑"的防线：
     入口闸有 `n∈[64,2048] ∧ k∈(0,64] ∧ k%8==0 ∧ nq<=16 ∧ r>0 ∧ m<16777215`
     **外加 p0/p1 的 32 B 对齐闸**，任何一条不满足都会静默 decline ⇒ 全绿 + 零信息。
  P3 **32 B 对齐**：从源码里解析 UB 偏移表，逐条验 `% 32 == 0` / 作张量基址的 `% 256 == 0`；
     再对每个用例验 `rowOff*4 % 32 == 0`、`kk*4 % 32 == 0`、`tot*8 % 32 == 0`、`nvu <= NB`。
  P4 **源码结构**（防回退）：
     ① 循环体里 `GatherMask(` **恰好 1 处**（父包是 2 处）；
     ② 整个函数体里 **没有任何 `qq` 标识符 / `Adds(qq` / `tmp0` / `tmp1` / `selv2`**；
     ③ 魔数链 5 条 op 逐字存在，且 `CompareScalar→Duplicate→GatherMask→` 与
        `Mins→Adds→Muls→Adds→Cast` **每一步之间都有 `PipeBarrier<PIPE_V>()`**；
     ④ 循环里 `PIPE_ALL` **恰好 2 道且都在 `if (a.ignSame` 里**；
     ⑤ 循环里没有 `o0i.SetValue` / `o1i.SetValue` 逐槽写；
     ⑥ 恒等表必须是 **float 域**建的：`ixf.SetValue((uint32_t)j, (float)j)` +
        `Adds(ixf[sp], ixf, (float)(int32_t)sp,` —— 且**全文件**不许出现 `(float)(<无符号>)`
        （AGENTS §4 第 7 条：AICore 禁 unsigned↔浮点强转）。
  P5 **覆盖率自证**：用 numpy 独立算每个用例的命中数 `h`，断言这张表里
     ① 有 `h == 0`；② 有 `1 <= h < k`（稀疏，尾部 `-1` 靠预填）；③ 有 `h > k`（超稠密）；
     ④ `k = 8/16/32/64` 全覆盖；⑤ `D = 2/3` 全覆盖；⑥ `FP16/FP32` 全覆盖；
     ⑦ `ignSame = 0/1` 全覆盖；⑧ `n = 64` 与 `n = 2048` 边界；⑨ 入口闸上下界反例各一。
  P6 **负向对照**（对拍器有分辨力 + 稀疏格真的覆盖了尾部 `-1`）：
     `hmax < k`（尾部真有空格）⇒ NEG 与 REF **必须**不同；`hmin >= k` ⇒ **必须**相同。
  P7 **每核负载自证**（AGENTS §9 ⑳）：`Σnq == m`，并列出每核 nq 值域。
  P8 **`GatherMask` 次数的 A/B 硬读数**（本包的核心机制）：
     T 列 `gmsk == Σnq_命中核`（**每查询恰好 1 次**）；
     PAR 列 `gmsk == 2·Σnq_命中核`（父包每查询 2 次）。
     ⇒ 这是"把 2 次全宽 `GatherMask` 砍成 1 次"的**运行期**证据，不是源码推断。

## 已知边界（不许当证据用）

* 这是**语义**对拍 + 运行期指令计数，**不是时间读数**。判题耗时一律 `[UNVERIFIED]`。
* 桩（`build/research/2dtile/shim2dt.h`）里的 `GatherMask` 只写 `w` 个元素
  （`for (i<calCount) if (mask) dst[w++] = src[i]`）⇒ 它**模拟不了**真机"按 8 lane / 32 B
  粒度落盘"的可能行为；`Cast(float→int32)` 也是 `(int32_t)` 截断实现（本包的值全为精确整数，
  截断 == 四舍五入，故本地等价；真机走的是已在 `v1942-cells-novs` 判题实证的 `CAST_ROUND`）。
* 本脚本能证的是「算法与写入序逐字节等价 + 每查询只有 1 次 `GatherMask`」，
  **不能**证「`GatherMask` 尾部不会多写 8 lane」（硬件行为，按 `[UNVERIFIED]` 记账）。

用法：
    python -X utf8 -B build/v1952_1gmask/test_v1952.py [包名，默认 v1952-us4-1gmask] [bn ...]
"""
import hashlib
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
PKG = argv[0] if argv else 'v1952-us4-1gmask'
BNS = [int(a) for a in argv[1:]] or [1, 20, 40]
PARENT = 'v1930-us4-novs'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
PKERNEL = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
assert os.path.isfile(PKERNEL), PKERNEL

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
    """稀疏线：x[j]=(j,0,..)，查询在 x[i] 旁 0.125 处 ⇒ h = 1 每查询（k>=8 时必然 h < k）。"""
    x = np.zeros((n, d), np.float32)
    x[:, 0] = np.arange(n, dtype=np.float32)
    return x


def pat_line_y(m, d):
    y = np.zeros((m, d), np.float32)
    y[:, 0] = np.arange(m, dtype=np.float32) + np.float32(0.125)
    y[:, 1] = np.float32(0.25)
    return y


def pat_allhit(n, d):
    """超稠密：全部点落在 0.125 格点上、坐标 <= 1.875（fp16 精确可表示），
    查询放在 (0.5,...) ⇒ r=100 时 **每个点都是命中** ⇒ h = n >> k。"""
    x = np.zeros((n, d), np.float32)
    j = np.arange(n, dtype=np.int64)
    x[:, 0] = (j % 16).astype(np.float32) * np.float32(0.125)
    if d >= 2:
        x[:, 1] = ((j // 16) % 16).astype(np.float32) * np.float32(0.125)
    if d >= 3:
        x[:, 2] = ((j // 256) % 16).astype(np.float32) * np.float32(0.125)
    return x


def pat_nohit(n, d):
    """零命中：点全在原点，查询挪到 +1000 ⇒ h = 0（整行 -1）。"""
    return np.zeros((n, d), np.float32)


def pat_grid(n, d, seed):
    """中密度：0.5 格点小盒（half=4）+ r 调过 ⇒ h 落在 1..n 中间段，和 k 有交叉。"""
    rng = np.random.default_rng(seed)
    return (rng.integers(-4, 5, size=(n, d)) * 0.5).astype(np.float32)


# name, builder-x, builder-y, n, m, d, k, r, dtype, ignSame, by
CASES = [
    # ---- 稀疏 h<k：(x 线 + 偏移查询) ----
    ('sp-line-d2-k8',          'line',     128,   8, 2,  8,   0.5, 'f32', 0, 1),
    ('sp-line-d3-k16',         'line',     128,   8, 3, 16,   0.5, 'f32', 0, 1),
    ('sp-line-d2-k32-f16',     'line',     128,   8, 2, 32,   0.5, 'f16', 0, 1),
    ('sp-line-d3-k64-f16',     'line',     256,   8, 3, 64,   0.5, 'f16', 0, 1),
    # ---- 超稠密 h>k ----
    ('dn-all-d2-k8',           'allhit',    64,   8, 2,  8, 100.0, 'f32', 0, 1),
    ('dn-all-d3-k16',          'allhit',    64,   8, 3, 16, 100.0, 'f32', 0, 1),
    ('dn-all-d2-k32-f16',      'allhit',    64,   8, 2, 32, 100.0, 'f16', 0, 1),
    ('dn-all-d3-k64-f16',      'allhit',  2048,   8, 3, 64, 100.0, 'f16', 0, 1),
    ('dn-all-d2-k64-n2048',    'allhit',  2048,  16, 2, 64, 100.0, 'f32', 0, 1),
    # ---- 零命中 h==0 ----
    ('zh-d2-k8',               'nohit',    128,   8, 2,  8,   0.5, 'f32', 0, 1),
    ('zh-d3-k16-f16',          'nohit',    128,   8, 3, 16,   0.5, 'f16', 0, 1),
    # ---- 中密度（h 与 k 交叉）----
    ('mx-grid-d2-k32',         'grid',    1024,  16, 2, 32,   0.5, 'f32', 0, 1),
    ('mx-grid-d3-k16-f16',     'grid',    1024,  16, 3, 16,   0.5, 'f16', 0, 1),
    ('mx-grid-d3-k64-f16',     'grid',    1024,  16, 3, 64,   0.5, 'f16', 0, 1),
    # ---- n 下界 64（入口闸贴着边界）----
    ('mx-grid-n64-d2-k64',     'grid',      64,   8, 2, 64,   0.5, 'f32', 0, 1),
    # ---- ignSame = 1（y 与 x 同一份点集）----
    ('ign-dn-d2-k8',           'sameall',   64,  64, 2,  8, 100.0, 'f32', 1, 1),
    ('ign-dn-d3-k16',          'sameall',   64,  64, 3, 16, 100.0, 'f32', 1, 1),
    ('ign-sp-d2-k16',          'sameline', 128, 128, 2, 16,   1.2, 'f32', 1, 1),
    ('ign-sp-d2-k32-f16',      'sameline', 128, 128, 2, 32,   1.2, 'f16', 1, 1),
    ('ign-zh-d3-k8-f16',       'sameline',  64,  64, 3,  8,   0.4, 'f16', 1, 1),
    # ---- 判题形状近似：c1（m=75、D=3、k=64、fp32、单批）----
    ('c1like-d3-k64-m75',      'grid',    2048,  75, 3, 64,   0.5, 'f32', 0, 1),
    # ---- c8 形状：bx==1 但 by>1（`seg == true` 走 `a.bx == 1` 那条腿）----
    ('c8like-d2-f16-by2',      'grid',     512,  16, 2, 64,   0.5, 'f16', 0, 2),
    ('c8like-d3-f16-by3',      'grid',     512,  24, 3, 16,   0.5, 'f16', 0, 3),
    # ---- 入口闸反例：n=32 < 64 / n=2049 > 2048 ⇒ 必须 decline，且输出仍与标量链逐字节相同 ----
    ('decl-n32-k8',            'line',      32,   8, 2,  8,   0.5, 'f32', 0, 1),
    ('decl-n2049-k8',          'line',    2049,   8, 2,  8,   0.5, 'f32', 0, 1),
]


def build_case(name, pat, n, m, d, k, r, dt, ign, by):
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
    px = [0, n]
    py = [int(round(m * i / by)) for i in range(by + 1)]
    return REF._mk_case(x, y, r, k, px, py, ignore_same=ign, dtype=dt)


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


def core_gate(n, k, r, nq):
    """与内核入口闸逐条对应的**单核**通过判据（32 B 对齐由测试的 aligned 分配保证）。"""
    return (n >= 64 and n <= 2048 and 0 < k <= 64 and (k % 8) == 0
            and r > 0.0 and nq <= 16)


def expect_counts(m, bn, n, k, r):
    """`hit`/`decl` 的**预登记**期望值（与内核入口闸逐条对应）。"""
    segs = [(a, b) for a, b in core_split(m, bn) if a < b]
    nhit = sum(1 for a, b in segs if core_gate(n, k, r, b - a))
    nqmax = max((b - a) for a, b in segs) if segs else 0
    return nhit, len(segs) - nhit, nqmax


def expect_gmsk(m, bn, n, k, r):
    """`GatherMask` 调用次数的期望：命中核的每条查询各 1 次（T 列）/ 2 次（PAR 列）。"""
    tot = 0
    for a, b in core_split(m, bn):
        if a < b and core_gate(n, k, r, b - a):
            tot += (b - a)
    return tot


# =====================================================================
# 1. 拼 TU（五列 + 插桩）
# =====================================================================
INSERT = '''
// [v1952] 本脚本私有的插桩：只数 `RadiusSmallDirect` 的进入次数，不改任何语义。
static long long v1952_hit  = 0;
static long long v1952_decl = 0;
#include <cstdlib>
#include <malloc.h>
#include <new>
template <class T> struct V1952Al64 {
    typedef T value_type;
    V1952Al64() = default;
    template <class U> V1952Al64(const V1952Al64<U> &) {}
    T *allocate(std::size_t n) {
        void *p = _aligned_malloc(n * sizeof(T) + 64, 64);
        if (!p) { throw std::bad_alloc(); }
        return (T *)p;
    }
    void deallocate(T *p, std::size_t) { _aligned_free(p); }
};
template <class A, class B> bool operator==(const V1952Al64<A> &, const V1952Al64<B> &) { return true; }
template <class A, class B> bool operator!=(const V1952Al64<A> &, const V1952Al64<B> &) { return false; }
'''

CALL = '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CALL_X = ('        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1))'
          ' { ++v1952_hit; return; } ++v1952_decl;')

DRV_ALLOC = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_ALLOC_X = '    std::vector<int64_t, V1952Al64<int64_t> > big((size_t)(2 * E + 2 * PAD), 424242);'

# 负向对照的锚点：尾部 -1.0f 预填（稀疏格真的靠它给空槽）。
# 必须带分号 —— 去掉分号的形态在 §4 的说明性注释里也出现过一次（那不是代码）。
NEG_ANCHOR = 'Duplicate(tmpf, -1.0f, kki);'


def compose(col, corrupt=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    ksrc = PKERNEL if col == 'PAR' else KERNEL
    core = ab.SIM.extract_core(ksrc)

    # (a) 机制插桩：进入 SmallDirect 就 +1（REF/B 列里恒 0 —— 它们不编这段）
    if core.count(CALL) != 1:
        raise SystemExit('内核里 SmallDirect 调用点不是恰好 1 处（%d）⇒ 源码结构变了' % core.count(CALL))
    core = core.replace(CALL, CALL_X)
    # (a2) P6 负向对照列：把尾部 -1 预填改成 -2。
    #      ⇒ 稀疏用例（h < k，尾部 [h, kk) 真有空格）**必须**比对出差异，
    #        超稠密用例（h >= k，没有空格）**必须**仍然相同。
    if corrupt:
        if core.count(NEG_ANCHOR) != 1:
            raise SystemExit('负向对照的锚点不是恰好 1 处（%d）' % core.count(NEG_ANCHOR))
        core = core.replace(NEG_ANCHOR, 'Duplicate(tmpf, -2.0f, kki);')
    # (b) 驱动：o0 的 32 B 对齐闸必须真的过 —— `std::vector` 只保证 16 B，
    #     `p0 = big.data() + 64` 一旦是 16 mod 32 就会**静默 decline**（本脚本要能区分这件事）。
    if drv.count(DRV_ALLOC) != 1:
        raise SystemExit('驱动里 big 的分配行不是恰好 1 处（%d）' % drv.count(DRV_ALLOC))
    drv = drv.replace(DRV_ALLOC, DRV_ALLOC_X)
    # (c) T / NEG / PAR 列把 1 参包装换成 3 参（不动内核、不动冻结脚本）
    if col in ('T', 'NEG', 'PAR'):
        old = '        RadiusRunRange<DD, FP16>(a);'
        if drv.count(old) != 1:
            raise SystemExit('驱动里 1 参调用不是恰好 1 处（%d）' % drv.count(old))
        drv = drv.replace(old, '        RadiusRunRange<DD, FP16, true>(a);')
    # (d) 机制计数：把驱动里的 ST3 行前置一条 `V1952 hit=/decl=`
    #     （`CALL_X` 在插桩里 +1；不改冻结驱动，只在生成的 TU 里打补丁）
    old3 = 'fprintf(stderr, "ST3 cmp='
    if drv.count(old3) != 1:
        raise SystemExit('驱动里 ST3 打印行不是恰好 1 处（%d）' % drv.count(old3))
    drv = drv.replace(old3,
                      'fprintf(stderr, "V1952 hit=%lld decl=%lld\\n", v1952_hit, v1952_decl);\n    ' + old3)

    parts = [
        '// 自动生成，勿手改（build/v1952_1gmask/test_v1952.py）  %s  col=%s' % (PKG, col),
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
    for m in re.finditer(r'constexpr uint32_t\s+(o\w+)\s*=\s*([^;]+);', src):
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
    uend = env.get('oO1', 0) + 8192
    log('  uEnd = %d B = %.2f KB  (<= 188 KB: %s)' % (uend, uend / 1024.0, uend <= 188 * 1024))
    if uend > 188 * 1024:
        bad += 1
    # 逐用例
    for (name, pat, n, m, d, k, r, dt, ign, by) in cases:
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
        # NB 容量：`tmpf` 只有 NB=2048 槽 ⇒ 门是 `n <= 2048`。
        # `n > 2048` 的用例是**故意的入口闸反例**（`decl-n2049-k8`），它必须 decline
        # ⇒ 只要"活着的格"都满足 `n <= 2048` 就够（P2 会单独验它是 decline）。
        if n <= 2048:
            alive_ok = True
        else:
            alive_ok = all(expect_counts(m, bn, n, k, r)[0] == 0 for bn in BNS)
            if not alive_ok:
                log('  E %s n=%d > NB=2048 但被判为可进入（tmpf 容量不足）' % (name, n)); bad += 1
    log('  ⇒ %s（%d 处）' % ('PASS' if bad == 0 else 'FAIL', bad))

    log('')
    log('== P4 源码结构（防回退到「2 次 GatherMask + qq 递推」）==')
    bad4 = 0

    def need(cond, msg):
        nonlocal bad4
        if not cond:
            log('  E ' + msg); bad4 += 1

    loop = src[src.index('    // 4. 正序逐查询'):src.index('    // 5. 整核统一 2 条 Cast')]

    def code_of(t):
        return '\n'.join(l.split('//')[0] for l in t.split('\n'))

    lcode = code_of(loop)
    bcode = code_of(body)

    # ① GatherMask 次数：循环里恰好 1 处（父包 2 处）
    need(lcode.count('GatherMask(') == 1,
         '循环里 `GatherMask(` 不是恰好 1 处（实为 %d）' % lcode.count('GatherMask('))
    # ② 整个函数体不许再有 qq / tmp0 / tmp1 / selv2（父包那 3 条满宽 op 全删）
    for tok in ('qq', 'tmp0', 'tmp1', 'selv2'):
        need(tok not in bcode, '函数体里仍残留标识符 `%s`（父包的满宽 op 没删干净）' % tok)
    need('Adds(qq' not in bcode, '函数体里仍有 `Adds(qq, ...)`')
    # ③ 魔数链 5 条 op 逐字存在 + 逐条屏障
    CHAIN = [
        ('CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al)', 'Duplicate(tmpf, -1.0f, kki)'),
        ('Duplicate(tmpf, -1.0f, kki)', 'GatherMask(tmpf.ReinterpretCast<int32_t>()'),
        ('selv);', 'Cast(o1i[rowOff], tmpf, RoundMode::CAST_ROUND, kki)'),
        ('Mins(ft, tmpf, 0.0f, kki)', 'Adds(ft, ft, 1.0f, kki)'),
        ('Adds(ft, ft, 1.0f, kki)', 'Muls(ft, ft, (float)(int32_t)(qi + 1), kki)'),
        ('Muls(ft, ft, (float)(int32_t)(qi + 1), kki)', 'Adds(ft, ft, -1.0f, kki)'),
        ('Adds(ft, ft, -1.0f, kki)', 'Cast(o0i[rowOff], ft, RoundMode::CAST_ROUND, kki)'),
    ]
    for a, b in CHAIN:
        need(a in lcode and b in lcode, '魔数链缺锚点 `%s` 或 `%s`' % (a, b))
        if a in lcode and b in lcode:
            i = lcode.index(a) + len(a)
            j = lcode.index(b)
            need(i <= j, '顺序错：`%s` 出现在 `%s` 之后' % (b, a))
            if i <= j:
                need(lcode[i:j].count('PipeBarrier<PIPE_V>()') >= 1,
                     '`%s` → `%s` 之间缺 `PipeBarrier<PIPE_V>()`' % (a[:24], b[:24]))
    for op in ('Mins(ft, tmpf, 0.0f, kki)',
               'Muls(ft, ft, (float)(int32_t)(qi + 1), kki)',
               'Cast(o1i[rowOff], tmpf, RoundMode::CAST_ROUND, kki)',
               'Cast(o0i[rowOff], ft, RoundMode::CAST_ROUND, kki)'):
        need(op in lcode, '缺 `%s`' % op)
    # ④ PIPE_ALL：循环里恰好 2 道，且都在 `if (a.ignSame` 分支里
    need(lcode.count('PipeBarrier<PIPE_ALL>') == 2,
         '循环里 PIPE_ALL 不是恰好 2 道（实为 %d）' % lcode.count('PipeBarrier<PIPE_ALL>'))
    ig = lcode[lcode.index('if (a.ignSame'):lcode.index('if (a.ignSame') + 320]
    need(ig.count('PipeBarrier<PIPE_ALL>') == 2, 'PIPE_ALL 没有全部落在 `if (a.ignSame` 分支里')
    # ⑤ 循环里没有逐槽写
    need(lcode.count('o0i.SetValue') == 0 and lcode.count('o1i.SetValue') == 0,
         '循环里仍有逐槽 SetValue（o0i=%d o1i=%d）'
         % (lcode.count('o0i.SetValue'), lcode.count('o1i.SetValue')))
    need(lcode.count('d2.SetValue(') == 1, 'ignSame 的 `d2.SetValue` 不在（应恰好 1 处）')
    # ⑥ 恒等表必须是 float 域建的，且全文件不许 (float)(<无符号>)
    need('ixf.SetValue((uint32_t)j, (float)j)' in bcode,
         '恒等表不是用 `ixf.SetValue((uint32_t)j, (float)j)` 建（float 域）')
    need('Adds(ixf[sp], ixf, (float)(int32_t)sp,' in bcode,
         '恒等表倍增不是 `Adds(ixf[sp], ixf, (float)(int32_t)sp, ...)`')
    need('LocalTensor<float>    ixf' in bcode or 'LocalTensor<float> ixf' in bcode,
         '`ixf` 不是 float 张量')
    need('ixi' not in bcode, '函数体里仍残留 int32 恒等表 `ixi`')
    badf = [m.group(0) for m in re.finditer(r'\(float\)\((?!int32_t)[^)]*\)', src)]
    need(len(badf) == 0, '文件里出现 `(float)(<非 int32_t 中转>)`（AGENTS §4 第 7 条禁 unsigned↔浮点）：%s'
         % sorted(set(badf))[:3])
    # ⑦ 入口闸的两条新闸（**拒绝式**合取：任一成立就 decline）
    need('a.m >= 16777215' in bcode, '缺 `a.m >= 16777215` 的 fp32 精确性 fail-closed 闸')
    log('  ⇒ %s（%d 处）' % ('PASS' if bad4 == 0 else 'FAIL', bad4))
    return bad + bad4


# =====================================================================
# 3. 主流程
# =====================================================================
def parse_cnt(err):
    m = re.search(r'V1952 hit=(\d+) decl=(\d+)', err or '')
    return (int(m.group(1)), int(m.group(2))) if m else (-1, -1)


def parse_gmsk(err):
    m = re.search(r'ST3 cmp=\d+ gmsk=(\d+)', err or '')
    return int(m.group(1)) if m else -1


def parse_vec(err):
    m = re.search(r'STAT dc=\d+ get=\d+ set=\d+ vec=(\d+)', err or '')
    return int(m.group(1)) if m else -1


def main():
    log('=' * 110)
    log('[%s] `SMALL_US == true` / `RadiusSmallDirect` 收尾 = 1× GatherMask + 32-lane 浮点魔数链'
        % PKG)
    log('=' * 110)
    with io.open(KERNEL, 'rb') as f:
        raw = f.read()
    log('  包=%s  %d B  crlf=%d  md5=%s' % (PKG, len(raw), raw.count(b'\r\n'),
                                           hashlib.md5(raw).hexdigest().upper()))
    sys.stdout.flush()
    src = raw.decode('utf-8', 'replace')
    praw = io.open(PKERNEL, 'rb').read()
    log('  父包=%s  %d B  crlf=%d  md5=%s' % (PARENT, len(praw), praw.count(b'\r\n'),
                                             hashlib.md5(praw).hexdigest().upper()))

    bad = static_checks(src, CASES)

    log('')
    log('== 编译五列（REF=标量链 / B=SMALL_US=false / T=本包 SMALL_US=true / '
        'PAR=父包 SMALL_US=true / NEG=T 故意写坏尾部 -1）==')
    exREf, _ = compose('REF')
    exB, _ = compose('B')
    exT, _ = compose('T')
    exPAR, _ = compose('PAR')
    exNEG, _ = compose('NEG', corrupt=True)

    log('')
    log('== 用例矩阵（%d 条 × bn=%s）==' % (len(CASES), ','.join(str(b) for b in BNS)))
    log('  %-24s %6s %5s %2s %3s %6s %5s %4s | %5s %5s %5s | %s'
        % ('用例', 'n', 'm', 'D', 'k', 'r', 'dt', 'ign', 'hmax', 'hmin', 'hmean', '判据'))
    cls = {'zero': 0, 'sparse': 0, 'dense': 0}
    axes = {'k': set(), 'd': set(), 'dt': set(), 'ign': set(), 'n': set()}
    sum_bad = 0
    ref1, hstat, cobj, alive_bn = {}, {}, {}, {}
    for (name, pat, n, m, d, k, r, dt, ign, by) in CASES:
        c = build_case(name, pat, n, m, d, k, r, dt, ign, by)
        cobj[name] = c
        hmax, hmin, hmean = hit_stats(c)
        hstat[name] = (hmax, hmin, k)
        alive_bn[name] = next((b for b in BNS if expect_counts(m, b, n, k, r)[0] > 0), None)
        tag = []
        if hmax == 0:
            tag.append('zero'); cls['zero'] += 1
        if 1 <= hmax < k:
            tag.append('sparse'); cls['sparse'] += 1
        if hmax > k:
            tag.append('dense'); cls['dense'] += 1
        axes['k'].add(k); axes['d'].add(d); axes['dt'].add(dt); axes['ign'].add(ign); axes['n'].add(n)
        log('  %-24s %6d %5d %2d %3d %6g %5s %4d | %5d %5d %5.1f | %s'
            % (name, n, m, d, k, r, dt, ign, hmax, hmin, hmean, '/'.join(tag) or '-'))
        for bn in BNS:
            outs, thr, gmsk, vecs = {}, {}, {}, {}
            for col, exe in (('REF', exREf), ('B', exB), ('T', exT), ('PAR', exPAR)):
                o = os.path.join(OUTD, '%s.%s.bn%d.%s.txt' % (PKG, name, bn, col))
                res, err = ab.run(exe, c, o, bn)
                outs[col] = res
                thr[col] = parse_cnt(err)
                gmsk[col] = parse_gmsk(err)
                vecs[col] = parse_vec(err)
            eh, ed, nqmax = expect_counts(m, bn, n, k, r)
            eg = expect_gmsk(m, bn, n, k, r)
            ok = (outs['REF'] is not None
                  and outs['REF'] == outs['B'] == outs['T'] == outs['PAR'])
            why = ''
            if not ok:
                sum_bad += 1
                if outs['REF'] is None:
                    why = ' REF 运行失败'
                else:
                    for a, b in (('REF', 'B'), ('B', 'T'), ('T', 'PAR')):
                        if outs[a] is not None and outs[b] is not None and outs[a] != outs[b]:
                            lim = min(len(outs[a]), len(outs[b]))
                            p = next((t for t in range(lim) if outs[a][t] != outs[b][t]), lim)
                            why += ' %s!=%s@%d' % (a, b, p)
            hT, dT = thr['T']
            hP, dP = thr['PAR']
            if bn == alive_bn.get(name):
                ref1[name] = outs['REF']
            if hT != eh or dT != ed:
                sum_bad += 1
                why += ' 机制未按预期触发(T hit=%d decl=%d 期望 %d/%d)' % (hT, dT, eh, ed)
            if hP != eh or dP != ed:
                sum_bad += 1
                why += ' PAR 机制计数不符(%d/%d)' % (hP, dP)
            # P8：GatherMask 次数 A/B —— 只在**全部核都进臂**时才是干净的读数
            #     （有核 decline 时会落进旧的向量门控路径，那条路自己也调 GatherMask）
            nsegs = len([1 for a, b in core_split(m, bn) if a < b])
            if nsegs > 0 and eh == nsegs:
                if gmsk['T'] != eg:
                    sum_bad += 1
                    why += ' T gmsk=%d != %d' % (gmsk['T'], eg)
                if gmsk['PAR'] != 2 * eg:
                    sum_bad += 1
                    why += ' PAR gmsk=%d != 2*%d' % (gmsk['PAR'], 2 * eg)
            else:
                why += ' (gmsk 免检: %d/%d 核进臂)' % (eh, nsegs)
            log('    bn=%-2d REF==B==T==PAR:%-5s T(hit/decl)=%d/%d 期望=%d/%d '
                'gmsk T/PAR=%d/%d 期望=%d/%d vec(T/PAR)=%d/%d nq_max=%d%s'
                % (bn, ok, hT, dT, eh, ed, gmsk['T'], gmsk['PAR'], eg, 2 * eg,
                   vecs['T'], vecs['PAR'], nqmax, why))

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
            (cls['dense'] >= 1, '缺 h>k 的格'),
            (axes['k'] == {8, 16, 32, 64}, 'k 没覆盖 8/16/32/64'),
            (axes['d'] == {2, 3}, 'D 没覆盖 2/3'),
            (axes['dt'] == {'f32', 'f16'}, 'dtype 没覆盖 f32/f16'),
            (axes['ign'] == {0, 1}, 'ignSame 没覆盖 0/1'),
            (64 in axes['n'] and 2048 in axes['n'], 'n 没覆盖 64 / 2048 边界'),
            (any(n < 64 for n in axes['n']) and any(n > 2048 for n in axes['n']),
             '缺入口闸 n<64 / n>2048 两个反例'),
            (len(CASES) >= 22, '用例数 < 22')):
        if not cond:
            log('  E ' + msg); cov += 1
    log('  ⇒ %s（%d 处；用例 %d 条）' % ('PASS' if cov == 0 else 'FAIL', cov, len(CASES)))
    bad += cov

    log('')
    log('== P6 负向对照（对拍器有分辨力 + 稀疏格真的覆盖了尾部 `-1`）==')
    log('  做法：把 T 列尾部 `Duplicate(tmpf, -1.0f, kk)` 改成 `-2.0f` 再编一次（NEG 列）。')
    log('  口径：在**该用例最先满足入口闸的那个 bn** 上跑（机制真跑的最小 bn）。')
    log('  预登记：`hmax < k`（尾部 [h,kk) 真有空格）⇒ NEG **必须**与 REF 不同；')
    log('          `hmin >= k`（kk 槽全被命中填满）⇒ NEG **必须**与 REF 相同。')
    log('  %-24s %6s %6s %-4s %-5s %-5s %s'
        % ('用例', 'hmax', 'hmin', 'k', 'bn', '期望', '实测'))
    p6 = 0
    n_dif = n_sam = 0
    skipped = []
    for (name, pat, n, m, d, k, r, dt, ign, by) in CASES:
        hmax, hmin, _ = hstat[name]
        if hmax < k:
            want = 'diﬀ'
        elif hmin >= k:
            want = 'same'
        else:
            continue
        bn6 = alive_bn.get(name)
        if bn6 is None:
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
    if len(skipped) != 2 or not all(s.startswith('decl') for s in skipped):
        log('  E 被跳过的格不是恰好那两个 `decl-*`（%s）' % skipped); p6 += 1
    log('  ⇒ %s（%d 处；diﬀ %d 例 / same %d 例 / skip %d 例）'
        % ('PASS' if p6 == 0 else 'FAIL', p6, n_dif, n_sam, len(skipped)))
    bad += p6

    log('')
    log('== P7 每核负载自证（AGENTS §9 ⑳：依赖「每核查询数」的分支必须报 每核 ok + Σnq == m）==')
    log('  口径：`hit` 就是「全部命中核 ok=1」；下面另把 Σnq 与 每核 nq 值域算清。')
    log('  %-6s %-4s %-6s %-14s %-6s %s' % ('m', 'bn', '非空核', '每核 nq', 'Σnq', 'Σnq==m'))
    p7 = 0
    seen = set()
    for (name, pat, n, m, d, k, r, dt, ign, by) in CASES:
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
    log('  * 本脚本证的是**算法与写入序逐字节等价** + **机制真跑** + **每查询恰好 1 次 GatherMask**')
    log('    + **32 B 对齐是常量结论**；它**不**给 µs，也**不能**证真机 `GatherMask` 尾部不按 8 lane 多写')
    log('    （见 NOTES.md 的 [UNVERIFIED]）。')
    with io.open(os.path.join(HERE, 'test_v1952.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
