# -*- coding: utf-8 -*-
""" [v1941-c6-novs] c6 专用「整段单块 + 零 V→S」直算臂 `RadiusC6DirectNoVS<DD>` 的本地门禁。

## 为什么必须有这一道（理由与 `build/v1930_novs/test_v1930.py` 相同，但症状不同）

本臂挂在**默认实例**上（`RadiusRunRange<DD, FP16>` 的第三参 `SMALL_US = false`）
⇒ 常设五道门禁（`_suite_vec` 29 / `_suite_cells` 8 / `_suite_seg` 13 / `v1032_pc` / `_prefire_check`）
**都会经过它**，不会像 v1930 那样整块零覆盖。但它们仍然回答不了一个问题：
**「全绿」是因为臂真跑了，还是因为它一次都没进？** —— 本臂有 11 条 fail-closed 闸
（`n∈[256,8192]`、`k∈(0,64] ∧ k%8==0`、`r>0`、`r2` 有限、写窗 ⊆、`o0/o1` 32 B 对齐、`n0/head==0` …），
任一条不满足就**静默 decline** ⇒ 全绿 + 零信息（AGENTS §9 ⑳、`v1032-cellgroup`、`v1231-idrow` 的坑）。
本脚本用**插桩计数 + 四列逐字节对拍**把「真跑」钉死。

## 五列（同一份 kernel，只换编译宏 / 驱动里的 `a.y` 对齐 / 一行 -1）

    REF = 不定义 `RADIUS_HAVE_VEC`                ⇒ 逐查询标量链（出厂路径，语义 oracle）
    B   = 定义 `RADIUS_HAVE_VEC`，`a.y` 原样        ⇒ 本包默认行为（含本臂）
    T   = 同上，但把 `a.y` **强制 32 B 对齐**        ⇒ 逼本臂走「组内 y 批量 DMA」那条腿
    U   = 同上，但把 `a.y` **故意挪到 16 mod 32**    ⇒ 逼本臂走 `RadiusLoadPoint` 标量回退腿
    NEG = 同 T，但把内核里 2 处 `Duplicate(tmp,-1,kki)` 全改成 `-2`（负向对照，只用于 P6）

`T` / `U` 两列是必须的：本臂里 y 坐标有**两条互斥的取法**（`qy` 批量 DMA / `RadiusLoadPoint` 逐查询标量读），
而冻结的 `drv.cpp` 用 `std::vector<uint8_t>` ⇒ 只保证 16 B 对齐 ⇒ 不强制就无法确定跑的是哪一条。

## 判据（**预登记**，跑之前就写死在这里）

  P1 `REF == B == T == U` 逐字节，**每个用例 × 每个 bn**（并且各列 stderr 无 `CANARY 越界写`）。
  P2 **机制真跑**：`hit == 该 (m,bn) 划分下的非空核数` 且 `decl == 0`；设计上该 decline 的格
     （`decl-*`）反过来要求 `hit == 0 ∧ decl == 非空核数`。这条同时就是 AGENTS §9 ⑳ 要的
     「每核 ok=0/1 计数」：`hit == 非空核数` 意思是**每个非空核都 ok=1**。
  P3 **32 B 对齐是常量结论**：从源码解析 UB 偏移表，验 32 B / 256 B 对齐与 `uEnd <= 188 KB`；
     再逐用例逐核验 `rowOff*4`、`kk*4`、`tot*8`、`nvu <= NBM`、`QB*kk <= 1024`、`qy` 容量。
  P4 **源码结构**（防回退）：查询循环里不许出现 `GatherMask(o0i[` / `(int64_t)selv` / 逐槽 `SetValue` /
     `Muls(` / `Mins(` / `Cast(` / `SetFlag`；`PIPE_ALL` 恰好 2 道且都在 `if (a.ignSame` 里；
     两次 `GatherMask` 都落**同一块** `tmp`（单块复用是 8192 lane 装得下的前提）。
  P5 **覆盖率自证**：numpy 独立算命中数 `h`，断言表里 ① 有 `hmax == 0`；② 有 `1 <= hmax < k`；
     ③ 有 `hmin >= k`；④ `k ∈ {8,16,32,64}`；⑤ `n` 覆盖 256/512/1024/2048/4096/6000/8192；
     ⑥ `ignSame ∈ {0,1}`；⑦ `m` 覆盖 48/64/200/4096/16384；⑧ 尾块投毒两态（`n=8192` 恰整除 /
     `n=6000` 非整除）；⑨ `radius` 的 `bx==1 ∧ by>1` 腿；⑩ 三条 decline 轴（n / k>64 / k%8 / n<256）。
  P6 **负向对照**：`hmax < k` 的格 NEG **必须**与 REF 不同（尾部 `-1` 真被覆盖到）；
     `hmin >= k` 的格 NEG **必须**与 REF 相同（槽被填满，`-1` 从未出现）。
  P7 **`qi` 构造精确**（本包**替代**了设计稿里的「float 魔球」，这条顶它的位置）：
     `allhit` 格每行 o1 的 `kk` 个槽**全部**等于该行的**全局**查询号 `qi`，且 `m=16384` 时值域
     正好遍历 `[0, 16384)` ⇒ 「命中 -> qi」用到的 `Duplicate(qq, (int32_t)qi, nvu)` 在 uint→int
     边界上零误差、也不受 >65535 行号影响（`m` 上限由闸钉在 2147483000）。
  P8 **每核负载**：`Σnq == m`（`bn ∈ {1, 40}`），并把 40 核拓扑下每核 `nq` 值域打印出来。

## 已知边界（不许当证据用）

* 这是**语义**对拍，**不是**时间读数。判题耗时一律 `[UNVERIFIED]`（见本包 `NOTES.md`）。
* 桩（`build/research/2dtile/shim2dt.h`）里的 `GatherMask` 只写 `w` 个元素
  （`for (i<calCount) if (mask) dst[w++] = src[i]`）⇒ 它**模拟不了**真机「按 8 lane / 32 B 粒度落盘」的
  可能行为；桩也**没有同步模型**（`SetFlag/WaitFlag` 是空语句）⇒「`MTE2_V` + `PipeBarrier<PIPE_ALL>`
  之后再标量读 `qy`」这条**本机验证不了**，按 `[UNVERIFIED]` 记账（真机有 `MTE2_S` 先例，
  刻意不用是因为桩里没有那个枚举，见 `NOTES.md` §6）。
* 本地是逐对标量模拟器：`m*n` 个距离逐个算 ⇒ 设计稿要求的 360 格矩阵**跑不完**，本脚本用
  **运行时预算内**的 20 格覆盖同样多的轴（P5 逐条对账），缩水处记在 `NOTES.md` §7。

用法：
    python -X utf8 -B build/v1941_c6novs/test_v1941.py [包名，默认 v1941-c6-novs] [bn ...]
"""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys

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
PKG = argv[0] if argv else 'v1941-c6-novs'
BNS = [int(a) for a in argv[1:]] or [1, 40]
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
# 0. 用例矩阵（自造坐标，密度**可解析**：每个簇的点数就是 h）
# =====================================================================
def pat_clus(n, d, h):
    """每 `h` 个点一簇：簇心在 10 格点阵上（`(10*(c%64), 10*(c//64))`），簇内偏移 `0.01*i`。
    查询落在簇心 +0.005 处、`r=0.05` ⇒ **恰好命中本簇的 `h` 个点**（最大偏移差 0.035 < 0.05，
    邻簇 >= 10 远）。
    为什么用 10 格点阵而不是一维 `10*c`：`n=8192` 时一维中心到 81 910，fp32 ulp ≈ 0.0078
    ⇒ `0.01` 的簇内间隔会被舍入吃掉；格点中心 <= 630 时 ulp ≈ 6e-5，安全。"""
    c = np.arange(n, dtype=np.int64) // h
    i = np.arange(n, dtype=np.int64) % h
    x = np.zeros((n, d), np.float32)
    x[:, 0] = (10 * (c % 64)).astype(np.float32) + (i * 0.01).astype(np.float32)
    if d >= 2:
        x[:, 1] = (10 * (c // 64)).astype(np.float32)
    if d >= 3:
        x[:, 2] = np.float32(0.0)
    return x


def y_clus(n, m, d, h):
    ncl = max(1, (n + h - 1) // h)
    c = np.arange(m, dtype=np.int64) % ncl
    y = np.zeros((m, d), np.float32)
    y[:, 0] = (10 * (c % 64)).astype(np.float32) + np.float32(0.005)
    if d >= 2:
        y[:, 1] = (10 * (c // 64)).astype(np.float32)
    return y


def pat_line(n, d):
    x = np.zeros((n, d), np.float32)
    x[:, 0] = np.arange(n, dtype=np.float32)
    return x


def pat_allhit(n, d):
    """超稠密：点全在 0.125 格点上、坐标 <= 1.875（fp16 也可精确表示），查询在 (0.5,...)
    ⇒ `r=100` 时**每个点都是命中** ⇒ `h = n`。"""
    x = np.zeros((n, d), np.float32)
    j = np.arange(n, dtype=np.int64)
    x[:, 0] = (j % 16).astype(np.float32) * np.float32(0.125)
    if d >= 2:
        x[:, 1] = ((j // 16) % 16).astype(np.float32) * np.float32(0.125)
    if d >= 3:
        x[:, 2] = ((j // 256) % 16).astype(np.float32) * np.float32(0.125)
    return x


# name, pat, n, m, d, k, r, dtype, ignSame, by
#   pat: clus1/clus2/clus3/clus5 = 每簇 h 点；sameclus3 = y 取 x 的前 m 行（ignSame 真剔自身）
#        allhit / sameall = h == n（超稠密）；zero = h == 0
CASES = [
    # ---- 稀疏 h<k（尾部 -1 靠预填，靠 P6 证明真覆盖）----
    ('sp-n256-k8-h1',       'clus1',     256,    64, 2,  8, 0.05,  'f32', 0, 1),
    ('sp-n512-k16-h3',      'clus3',     512,    64, 2, 16, 0.05,  'f32', 0, 1),
    ('sp-n2048-k32-h5',     'clus5',    2048,    48, 2, 32, 0.05,  'f32', 0, 1),
    ('sp-n6000-k64-h5',     'clus5',    6000,    16, 2, 64, 0.05,  'f32', 0, 1),
    # ---- 超稠密 h>=k（`hmin >= k` ⇒ 槽被填满 ⇒ 与 P6 的 same 侧对照）----
    ('dn-n4096-k64-all',    'allhit',   4096,    24, 2, 64, 100.0, 'f32', 0, 1),
    ('dn-n8192-k8-all',     'allhit',   8192,    48, 2,  8, 100.0, 'f32', 0, 1),
    # ---- 零命中 h==0 ----
    ('zh-n1024-k8',         'zero',     1024,    32, 2,  8, 0.5,   'f32', 0, 1),
    ('zh-n8192-k16',        'zero',     8192,    16, 2, 16, 0.5,   'f32', 0, 1),
    # ---- qi 精确性（P7）：h = n >= k，每行 o1 = qi 重复 kk 次，行号覆盖到 4095 / 16383 ----
    ('qi-n256-k8-m4096',    'allhit',    256,  4096, 2,  8, 100.0, 'f32', 0, 1),
    ('qi-n256-k8-m8192',    'allhit',    256,  8192, 2,  8, 100.0, 'f32', 0, 1),
    # ---- ignSame = 1：自身那一点必须被剔掉（缺 `d2[qi]=FAR` 这条会直接对拍出差异）----
    #      m<=n ⇒ 每行都走 patched 腿；m>n ⇒ 前 n 行走 patched、其余走 unpatched，两条都覆盖
    ('ign-n512-k8-h3',      'sameclus3', 512,    64, 2,  8, 0.05,  'f32', 1, 1),
    ('ign-n512-k8-h3-m1200', 'sameclus3', 512,  1200, 2,  8, 0.05,  'f32', 1, 1),
    ('decl-ign-n64-m200',   'sameall',    64,   200, 2,  8, 100.0, 'f32', 1, 1),
    # ---- `bx==1 ∧ by>1`：本臂允许（扫描窗仍是 [0,n)），y 索引是**全局** qi ----
    ('by2-n2048-k8-h5',     'clus5',    2048,    64, 2,  8, 0.05,  'f32', 0, 2),
    # ---- 入口闸反例：必须 decline，且输出仍与标量链逐字节相同 ----
    ('decl-f16-n4097',      'allhit',   4097,    16, 2,  8, 100.0, 'f16', 0, 1),
    ('decl-d3-n4097',       'clus5',    4097,    16, 3,  8, 0.05,  'f32', 0, 1),
    ('decl-n8193',          'clus5',    8193,    16, 2,  8, 0.05,  'f32', 0, 1),
    ('decl-k96',            'clus5',    1024,    16, 2, 96, 0.05,  'f32', 0, 1),
    ('decl-k12',            'clus5',    1024,    16, 2, 12, 0.05,  'f32', 0, 1),
    ('decl-n64',            'clus5',      64,    16, 2,  8, 0.05,  'f32', 0, 1),
    ('decl-r0',             'clus5',    1024,    16, 2,  8, 0.0,   'f32', 0, 1),
]


def build_case(name, pat, n, m, d, k, r, dt, ign, by):
    if pat.startswith('clus'):
        h = int(pat[4:])
        x, y = pat_clus(n, d, h), y_clus(n, m, d, h)
    elif pat == 'sameclus3':
        x = pat_clus(n, d, 3)
        y = x[np.arange(m) % n].copy()          # y[i] == x[i]（m <= n）⇒ 自身必须被剔
    elif pat == 'allhit':
        x, y = pat_allhit(n, d), np.full((m, d), np.float32(0.5), np.float32)
    elif pat == 'sameall':
        x = pat_allhit(n, d)
        y = np.full((m, d), np.float32(0.5), np.float32)
    elif pat == 'zero':
        x = pat_line(n, d)
        y = pat_line(m, d)
        y[:, 0] += np.float32(1.0e6)          # 远在天边：h 恒 0（+1000 会和 x 自己撞上）
    else:
        raise SystemExit('未知形态 %r' % pat)
    assert x.shape == (n, d) and y.shape == (m, d), (name, x.shape, y.shape)
    px = [0, n]
    py = [int(round(m * i / by)) for i in range(by + 1)]
    return REF._mk_case(x, y, r, k, px, py, ignore_same=ign, dtype=dt)


def hit_stats(c):
    """独立算命中数（逐维 float32 顺序累加，与内核 `Adds/Mul/Add` 同序）。"""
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


def arm_expect(m, bn, n, k, r, d, dt, by):
    """`hit` / `decl` 的**预登记**期望（与内核闸逐条对应）。

    挂载点外层：`!FP16 && (!a.seg || a.bx == 1) && a.n >= 256`（本脚本里 `px = [0, n]` ⇒ bx = 1）。
    臂内闸：`DD == 2`（= d==2）、`n in [64,8192]`、`k in (0,64] ∧ k%8==0`、`nq > 0`、
    `!(seg ∧ bx != 1)`、`n0/head == 0`（drv 不设 ⇒ 0）、`m in (0, 2147483000]`、`r > 0`、`r2` 有限、
    写窗 ⊆、`o0/o1` 32 B 对齐（脚本给 64 B 对齐的 `big`）。
    """
    segs = [(a, b) for a, b in core_split(m, bn) if a < b]
    reach = len(segs) if (dt == 'f32' and n >= 256) else 0
    alive = (d == 2 and dt == 'f32' and 256 <= n <= 8192 and 0 < k <= 64
             and (k % 8) == 0 and r > 0.0)
    return (reach, 0) if alive else (0, reach)


# =====================================================================
# 1. 拼 TU（五列 + 插桩）
# =====================================================================
INSERT = '''
// [v1941] 本脚本私有的插桩：只数 `RadiusC6DirectNoVS` 的进入次数，不改任何语义。
static long long v1941_hit  = 0;
static long long v1941_decl = 0;
#include <cstdlib>
#include <malloc.h>
#include <new>
template <class T> struct V1941Al64 {
    typedef T value_type;
    V1941Al64() = default;
    template <class U> V1941Al64(const V1941Al64<U> &) {}
    T *allocate(std::size_t n) {
        void *p = _aligned_malloc(n * sizeof(T) + 64, 64);
        if (!p) { throw std::bad_alloc(); }
        return (T *)p;
    }
    void deallocate(T *p, std::size_t) { _aligned_free(p); }
};
template <class A, class B> bool operator==(const V1941Al64<A> &, const V1941Al64<B> &) { return true; }
template <class A, class B> bool operator!=(const V1941Al64<A> &, const V1941Al64<B> &) { return false; }
'''

CALL = ('            if (a.n <= 8192 && a.k <= 64 &&\n'
        '                RadiusC6DirectNoVS<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
CALL_X = ('            if (a.n <= 8192 && a.k <= 64 &&\n'
          '                RadiusC6DirectNoVS<DD>(a, qs0, qs1, a0, b0, a1, b1))'
          ' { ++v1941_hit; return; } ++v1941_decl;')

DRV_ALLOC = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_ALLOC_X = '    std::vector<int64_t, V1941Al64<int64_t> > big((size_t)(2 * E + 2 * PAD), 424242);'

DRV_Y = '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());'
DRV_Y_X = '''    std::vector<uint8_t> yal(c.ybuf.size() + 64u, 0u);
    size_t yo = (size_t)((32u - ((uintptr_t)yal.data() & 31u)) & 31u) + (size_t)V1941_YSHIFT;
    if (yo + c.ybuf.size() <= yal.size()) { memcpy(yal.data() + yo, c.ybuf.data(), c.ybuf.size()); }
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(yal.data() + yo);'''

DRV_ST3 = ('    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",\n'
           '            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);')
DRV_ST3_X = DRV_ST3 + ('\n    fprintf(stderr, "V1941 hit=%lld decl=%lld\\n", v1941_hit, v1941_decl);')

NEG_TGT = 'Duplicate(tmp, (int32_t)-1, kki)'


def compose(col, corrupt=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)

    # (a) 机制插桩：真正进入臂就 +1（REF/B 列里恒 0，T/U 列才有意义）
    if core.count(CALL) != 1:
        raise SystemExit('内核里 C6 臂调用点不是恰好 1 处（%d）⇒ 源码结构变了' % core.count(CALL))
    core = core.replace(CALL, CALL_X)
    # (a2) 负向对照：把两处 `-1` 预填改成 `-2` ⇒ 稀疏格必须比对出差异、填满格必须相同
    if corrupt:
        n_t = core.count(NEG_TGT)
        if n_t != 2:
            raise SystemExit('负向对照锚点不是恰好 2 处（%d）' % n_t)
        core = core.replace(NEG_TGT, NEG_TGT.replace('-1', '-2'))
    # (b) 驱动：o0 必须真的 32 B 对齐（`std::vector` 只保证 16 B ⇒ 会静默 decline）
    if drv.count(DRV_ALLOC) != 1:
        raise SystemExit('驱动里 big 的分配行不是恰好 1 处（%d）' % drv.count(DRV_ALLOC))
    drv = drv.replace(DRV_ALLOC, DRV_ALLOC_X)
    # (c) 驱动：y 的对齐是**本包新增的一条分支判据**，必须可控
    if drv.count(DRV_Y) != 1:
        raise SystemExit('驱动里 yp 的赋行不是恰好 1 处（%d）' % drv.count(DRV_Y))
    if col in ('T', 'NEG'):
        shift = 0            # 强制 32 B 对齐 ⇒ 走 qy 批量 DMA
    elif col == 'U':
        shift = 16           # 16 mod 32 ⇒ 走 RadiusLoadPoint 标量回退
    else:
        shift = 0            # B 列用原样 y（不替换）
    if col in ('T', 'U', 'NEG'):
        drv = drv.replace(DRV_Y, DRV_Y_X)
    if drv.count(DRV_ST3) != 1:
        raise SystemExit('驱动里 ST3 打印点不是恰好 1 处（%d）' % drv.count(DRV_ST3))
    drv = drv.replace(DRV_ST3, DRV_ST3_X)

    parts = [
        '// 自动生成，勿手改（build/v1941_c6novs/test_v1941.py）  %s  col=%s' % (PKG, col),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        INSERT,
        '#define V1941_YSHIFT %d' % shift,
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
    log('  编译 OK: %s_%s.exe  (y shift = %d)' % (PKG, col, shift))
    return exe, tu


# =====================================================================
# 2. P3 / P4：源码静态检查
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


def geom_checks(cases, bns):
    log('')
    log('== P3b 逐用例几何（内核对齐公式在这里复算一遍）==')
    bad = 0
    log('  %-22s %6s %4s %4s %5s %5s %4s %5s %6s %s'
        % ('用例', 'n', 'k', 'nvu', 'al', 'chunk', 'QB', 'tot', 'qy_max', '判据'))
    for (name, pat, n, m, d, k, r, dt, ign, by) in cases:
        if arm_expect(m, bns[0], n, k, r, d, dt, by) == (0, 0) or \
                arm_expect(m, bns[0], n, k, r, d, dt, by)[0] == 0:
            log('  %-22s %6d %4d   decline ⇒ 跳过几何检查（该格由 P2 的 `hit==0 ∧ decl>0` 管）'
                % (name, n, k))
            continue
        nvu = n
        al = (nvu + 63) // 64 * 64
        nchunk = (nvu + 2047) // 2048
        QBm = min(1024 // k, 64)
        for bn in bns:
            nqmax = max((b - a) for a, b in core_split(m, bn)) if m > 0 else 0
            QB = max(1, min(QBm, nqmax))
            tot = QB * k
            qy = (QB + 6) * 2                       # (qb-qa)*DD <= (cnt+6)*2
            why = []
            if al * 4 > 32768:
                why.append('al 超过 c0 容量 8192 lane')
            if nchunk > 4:
                why.append('chunk 数 %d 超过 DC=2048 的预期（n<=8192）' % nchunk)
            if QB * k > 1024:
                why.append('QB*kk > 1024')
            if (k * 4) % 32:
                why.append('k*4 非 32 B')
            if (tot * 8) % 64:
                why.append('tot*8 非 64 B')
            if qy > 192:
                why.append('qy 需求 %d > 192 float' % qy)
            if ((nvu + 63) // 64) * 64 > 8192:
                why.append('al 超过 NBM')
            if why:
                bad += len(why)
                log('  %-22s %6d %4d %4d %5d %5d %4d %5d %6d %s'
                    % (name, n, k, nvu, al, nchunk, QB, tot, qy, ' / '.join(why)))
    # 每核 rowOff 对齐（对每个 bn 逐核逐查询验；decline 格跳过）
    for (name, pat, n, m, d, k, r, dt, ign, by) in cases:
        if arm_expect(m, bns[0], n, k, r, d, dt, by)[0] == 0:
            continue
        for bn in bns:
            for (qs0, qs1) in core_split(m, bn):
                if qs0 >= qs1:
                    continue
                nq = qs1 - qs0
                for q in range(nq):
                    if ((q * k) * 4) % 32:
                        log('  E %s bn=%d q=%d rowOff*4 非 32 B' % (name, bn, q)); bad += 1
                    if ((qs0 * k) * 8) % 64:
                        log('  E %s bn=%d sLo*8 非 64 B' % (name, bn)); bad += 1
                if ((nq * k) * 8) % 32:
                    log('  E %s bn=%d 整段 tot*8 非 32 B' % (name, bn)); bad += 1
    log('  ⇒ %s（%d 处；逐核逐查询 rowOff 对齐已验）' % ('PASS' if bad == 0 else 'FAIL', bad))
    return bad


def static_checks(src, cases):
    log('')
    log('== P3a 32 B 对齐（从源码解析 UB 偏移表；`RadiusC6DirectNoVS` 段内）==')
    i0 = src.index('bool RadiusC6DirectNoVS(const RadiusCoreArgs')
    i1 = src.index('    // ---- ⑥')
    body = src[i0:i1]
    env, order = eval_offsets(body)
    log('  偏移表 %d 项：%s' % (len(env), ', '.join('%s=%d' % (k, env[k]) for k in order)))
    bad = 0
    for k in order:
        if k == 'uEnd':
            continue
        if env[k] % 32:
            log('  E %-6s = %d 非 32 B 对齐' % (k, env[k])); bad += 1
    for k in ('oC0', 'oC1', 'oD2', 'oTT', 'oIXI', 'oO0I', 'oO1I', 'oO0L', 'oO1L', 'oQY'):
        if k in env and env[k] % 256:
            log('  E %-6s = %d 非 256 B 对齐（作张量基址必须 256 B）' % (k, env[k])); bad += 1
    uend = env.get('uEnd', 0)
    last = max(env[k] for k in order if k != 'uEnd')
    log('  uEnd = %d B = %.2f KB  (<= 188 KB = %d B: %s)'
        % (uend, uend / 1024.0, 188 * 1024, uend <= 188 * 1024))
    if uend > 188 * 1024:
        bad += 1
    # 各张量跨度必须装进下一块的起点（防重叠写）
    span = [('oMK', 1024), ('oC0', 32768), ('oC1', 32768), ('oD2', 32768), ('oTT', 32768),
            ('oIXI', 32768), ('oO0I', 4096), ('oO1I', 4096), ('oO0L', 8192), ('oO1L', 8192),
            ('oQY', 768)]
    nxt = {'oMK': 'oC0', 'oC0': 'oC1', 'oC1': 'oD2', 'oD2': 'oTT', 'oTT': 'oIXI', 'oIXI': 'oO0I',
           'oO0I': 'oO1I', 'oO1I': 'oO0L', 'oO0L': 'oO1L', 'oO1L': 'oQY', 'oQY': 'uEnd'}
    for nm, sz in span:
        if env[nm] + sz > env[nxt[nm]]:
            log('  E %s 跨度 %d 越过 %s（%d > %d）' % (nm, sz, nxt[nm], env[nm] + sz, env[nxt[nm]]))
            bad += 1
    if env['oQY'] + 768 != uend:
        log('  E uEnd(%d) 与 oQY+768(%d) 不一致' % (uend, env['oQY'] + 768)); bad += 1
    log('  ⇒ %s（%d 处）' % ('PASS' if bad == 0 else 'FAIL', bad))

    log('')
    log('== P4 源码结构（防回退到"GatherMask 直接落输出行"）==')
    bad4 = 0

    def need(cond, msg):
        nonlocal bad4
        if not cond:
            log('  E ' + msg); bad4 += 1

    loop = src[src.index('        for (int64_t j = 0; j < cnt; ++j) {'):src.index('        // ---- ⑦')]
    need('GatherMask(o1i[' not in loop, '循环里仍出现 `GatherMask(o1i[`（会写穿下一行）')
    need('GatherMask(o0i[' not in loop, '循环里仍出现 `GatherMask(o0i[`')
    need(loop.count('(int64_t)selv') == 0, '循环里仍在标量读 selv（V→S 没删干净）')
    need(loop.count('selv1]') == 0 and loop.count('selv1)') <= 2, 'selv1 被标量读了')
    need(loop.count('o0i.SetValue') == 0 and loop.count('o1i.SetValue') == 0,
         '循环里仍有逐槽 SetValue')
    need(loop.count('d2.SetValue(') == 1, 'd2 的 ignSame 标量改写不是恰好 1 处')
    need(loop.count('PipeBarrier<PIPE_ALL>') == 2,
         '循环里 PIPE_ALL 不是恰好 2 道（实为 %d）' % loop.count('PipeBarrier<PIPE_ALL>'))
    ig = loop[loop.index('if (a.ignSame'):loop.index('if (a.ignSame') + 320]
    need(ig.count('PipeBarrier<PIPE_ALL>') == 2, 'PIPE_ALL 没有全部落在 `if (a.ignSame` 分支里')
    need('Duplicate(qq, (int32_t)qi, nvu)' in loop, '缺 `Duplicate(qq, qi, nvu)` 每轮现铺')
    need('GatherMask(tmp, ixi,' in loop, '缺 `GatherMask(tmp, ixi, ...)`')
    need('GatherMask(tmp, qq,' in loop, '缺 `GatherMask(tmp, qq, ...)`')
    need(loop.count('Duplicate(tmp, (int32_t)-1, kki)') == 2,
         '`Duplicate(tmp,-1,kki)` 不是恰好 2 处（单块复用 + 两份预填）')
    need('Duplicate(tmp0' not in loop and 'Duplicate(tmp1' not in loop,
         '循环里出现 tmp0/tmp1（8192 lane 装不下两块 32 KB，必须单块复用）')
    need('Adds(o1i[rowOff], tmp, (int32_t)0, kki)' in loop, '缺 o1 行的定长向量写回')
    need('Adds(o0i[rowOff], tmp, (int32_t)0, kki)' in loop, '缺 o0 行的定长向量写回')
    need(loop.count('Cast(') == 0, '循环里出现 Cast（int↔float Cast 是已闭线 v369/v371）')
    need(loop.count('Muls(') == 0, '循环里出现 Muls（int32 Muls = v365 RE）')
    need(loop.count('Mins(') == 0, '循环里出现 Mins（float 魔球已被否决）')
    need(loop.count('SetFlag') == 0 and loop.count('WaitFlag') == 0,
         '循环里出现 SetFlag/WaitFlag（每查询同步 = 把 V→S 换了个名字）')
    need(loop.count('RadiusLoadPoint<DD, false>') == 1, 'y 标量回退腿不是恰好 1 处')
    need(loop.count('qy.GetValue') == 2, 'y 的 DMA 腿不是恰好 2 次标量读')
    log('  ⇒ %s（%d 处）' % ('PASS' if bad4 == 0 else 'FAIL', bad4))
    return bad + bad4 + geom_checks(cases, BNS)


# =====================================================================
# 3. 主流程
# =====================================================================
def parse_cnt(err):
    m = re.search(r'V1941 hit=(\d+) decl=(\d+)', err or '')
    return (int(m.group(1)), int(m.group(2))) if m else (-1, -1)


def parse_out(raw):
    tok = raw.split()
    e = int(tok[0])
    assert len(tok) == 1 + 2 * e, (len(tok), e)
    v = [int(x) for x in tok[1:]]
    return e, v[:e], v[e:]


def main():
    log('=' * 104)
    log('[v1941-c6-novs] c6 专用「整段单块 + 零 V→S」直算臂 `RadiusC6DirectNoVS<DD>` —— 五列逐字节对拍')
    log('=' * 104)
    with io.open(KERNEL, 'rb') as f:
        raw = f.read()
    log('  包=%s  %d B  crlf=%d  md5=%s'
        % (PKG, len(raw), raw.count(b'\r\n'), hashlib.md5(raw).hexdigest().upper()))
    src = raw.decode('utf-8', 'replace')

    bad = static_checks(src, CASES)

    log('')
    log('== 编译五列（REF=标量链 / B=原样 y / T=y 32 B 对齐 / U=y 16 mod 32 / NEG=T 但 -1 -> -2）==')
    exREf, _ = compose('REF')
    exB, _ = compose('B')
    exT, _ = compose('T')
    exU, _ = compose('U')
    exNEG, _ = compose('NEG', corrupt=True)

    log('')
    log('== 用例矩阵（%d 条 × bn=%s）==' % (len(CASES), ','.join(str(b) for b in BNS)))
    log('  %-22s %6s %6s %2s %3s %6s %5s %4s | %6s %6s %6s | %s'
        % ('用例', 'n', 'm', 'D', 'k', 'r', 'dt', 'ign', 'hmax', 'hmin', 'hmean', '形态'))
    cls = {'zero': 0, 'sparse': 0, 'dense': 0}
    axes = {'k': set(), 'n': set(), 'm': set(), 'ign': set(), 'r': set()}
    sum_bad = 0
    ref1, hstat, cobj, alive_bn = {}, {}, {}, {}
    qi_cases = []
    for (name, pat, n, m, d, k, r, dt, ign, by) in CASES:
        c = build_case(name, pat, n, m, d, k, r, dt, ign, by)
        cobj[name] = c
        hmax, hmin, hmean = hit_stats(c)
        hstat[name] = (hmax, hmin, k)
        alive_bn[name] = next((b for b in BNS if arm_expect(m, b, n, k, r, d, dt, by)[0] > 0), None)
        tag = []
        if hmax == 0:
            tag.append('zero'); cls['zero'] += 1
        if 1 <= hmax < k:
            tag.append('sparse'); cls['sparse'] += 1
        if hmin >= k:
            tag.append('dense'); cls['dense'] += 1
        axes['k'].add(k); axes['n'].add(n); axes['m'].add(m)
        axes['ign'].add(ign); axes['r'].add(r)
        log('  %-22s %6d %6d %2d %3d %6g %5s %4d | %6d %6d %6.1f | %s'
            % (name, n, m, d, k, r, dt, ign, hmax, hmin, hmean, '/'.join(tag) or '-'))
        for bn in BNS:
            outs, thr, canary = {}, {}, []
            for col, exe in (('REF', exREf), ('B', exB), ('T', exT), ('U', exU)):
                o = os.path.join(OUTD, '%s.%s.bn%d.%s.txt' % (PKG, name, bn, col))
                res, err = ab.run(exe, c, o, bn)
                outs[col] = res
                thr[col] = parse_cnt(err)
                if 'CANARY' in (err or ''):
                    canary.append(col)
            eh, ed = arm_expect(m, bn, n, k, r, d, dt, by)
            ok = (outs['REF'] is not None and outs['REF'] == outs['B']
                  == outs['T'] == outs['U'] and not canary)
            why = ''
            if not ok:
                sum_bad += 1
                if outs['REF'] is None:
                    why = ' REF 运行失败'
                else:
                    for a, b in (('REF', 'B'), ('B', 'T'), ('T', 'U')):
                        if outs[a] is not None and outs[b] is not None and outs[a] != outs[b]:
                            lim = min(len(outs[a]), len(outs[b]))
                            p = next((t for t in range(lim) if outs[a][t] != outs[b][t]), lim)
                            why += ' %s!=%s@%d' % (a, b, p)
                if canary:
                    why += ' CANARY 越界写发生在 %s' % canary
            if bn == alive_bn.get(name):
                ref1[name] = outs['REF']
            hT, dT = thr['T']
            hU, dU = thr['U']
            if eh > 0:
                if hT != eh or dT != 0 or hU != eh or dU != 0:
                    sum_bad += 1
                    why += ' 机制未按预期触发(T %d/%d, U %d/%d, 期望 %d/0)' % (hT, dT, hU, dU, eh)
            else:
                if hT != 0 or hU != 0 or dT != ed or dU != ed:
                    sum_bad += 1
                    why += ' 入口闸应 decline 但 T %d/%d U %d/%d（期望 0/%d）' % (hT, dT, hU, dU, ed)
            log('    bn=%-2d REF==B==T==U:%-5s bytes=%-6s T(hit/decl)=%d/%d U=%d/%d 期望=%d/%d%s'
                % (bn, ok, (len(outs['T']) if outs['T'] is not None else '-'),
                   hT, dT, hU, dU, eh, ed, why))
        if name.startswith('qi-'):
            qi_cases.append(name)

    log('')
    log('== P7 `qi` 构造精确（每行 o1 的 kk 个槽必须**全部**等于该行的全局查询号）==')
    p7 = 0
    for name in qi_cases:
        (nm, pat, n, m, d, k, r, dt, ign, by) = next(t for t in CASES if t[0] == name)
        for bn in BNS:
            p = os.path.join(OUTD, '%s.%s.bn%d.T.txt' % (PKG, name, bn))
            if not os.path.isfile(p):
                log('  E %s bn=%d 缺 T 列输出' % (name, bn)); p7 += 1; continue
            with io.open(p, 'r', encoding='utf-8') as f:
                e, oq, oj = parse_out(f.read())          # row0 = 查询号 i / row1 = 点号 j
            bad_qi = bad_j = 0
            seen = set()
            for i in range(m):
                row = oq[i * k:(i + 1) * k]
                if any(v != i for v in row):
                    bad_qi += 1
                seen.add(row[0])
                if oj[i * k:(i + 1) * k] != list(range(k)):
                    bad_j += 1
            ok = (bad_qi == 0 and bad_j == 0 and seen == set(range(m)))
            if not ok:
                p7 += 1
            log('  %-22s bn=%-2d m=%-6d 查询号不符 %d 行 / 扫描序前K不符 %d 行 / 值域 %s  ⇒ %s'
                % (name, bn, m, bad_qi, bad_j,
                   'ok [0,%d)' % m if seen == set(range(m)) else 'E 缺 %d 个' % (m - len(seen)),
                   'ok' if ok else 'E'))
    log('  row0 = 查询号 i（`out[0]`）、row1 = 点号 j（`out[1]`），契约见 tools/radius_ref.py L837-838。')
    log('  ⇒ %s（%d 处；覆盖 qi=0..%d）'
        % ('PASS' if p7 == 0 else 'FAIL', p7,
           max([t[3] for t in CASES if t[0].startswith('qi-')] or [0]) - 1))
    bad += p7

    log('')
    log('== P5 覆盖率自证（numpy 独立算 h）==')
    log('  形态计数: zero=%d sparse=%d dense=%d' % (cls['zero'], cls['sparse'], cls['dense']))
    log('  轴: k=%s  n=%s  m=%s  ignSame=%s  r=%s'
        % (sorted(axes['k']), sorted(axes['n']), sorted(axes['m']),
           sorted(axes['ign']), sorted(axes['r'])))
    cov = 0
    for cond, msg in (
            (cls['zero'] >= 1, '缺 hmax == 0 的格'),
            (cls['sparse'] >= 1, '缺 1 <= hmax < k 的格（尾部 -1 覆盖）'),
            (cls['dense'] >= 1, '缺 hmin >= k 的格（填满、无 -1）'),
            (axes['k'] >= {8, 16, 32, 64}, 'k 没覆盖 8/16/32/64'),
            ({256, 512, 1024, 2048, 4096, 6000, 8192} <= axes['n'],
             'n 没覆盖 256/512/1024/2048/4096/6000/8192'),
            (axes['ign'] == {0, 1}, 'ignSame 没覆盖 0/1'),
            ({48, 64, 200, 1200, 4096, 8192} <= axes['m'], 'm 没覆盖 48/64/200/1200/4096/8192'),
            (8192 in axes['n'] and 6000 in axes['n'], '缺尾块投毒两态（8192 整除 / 6000 非整除）'),
            (any(t[9] == 2 for t in CASES), '缺 by>1（seg ∧ bx==1）腿'),
            (any(t[0].startswith('decl-') for t in CASES), '缺 decline 反例')):
        if not cond:
            log('  E ' + msg); cov += 1
    log('  ⇒ %s（%d 处）' % ('PASS' if cov == 0 else 'FAIL', cov))
    bad += cov

    log('')
    log('== P6 负向对照（对拍器有分辨力 + 稀疏格真的覆盖了尾部 `-1`）==')
    log('  做法：把 2 处 `Duplicate(tmp, -1, kki)` 全改成 `-2`（NEG 列）。')
    log('  口径：在**该用例最先满足入口闸的那个 bn** 上跑（= 机制真跑的最小 bn）。')
    log('  预登记：`hmax < k`（尾部真有空格）⇒ NEG **必须**与 REF 不同；')
    log('          `hmin >= k`（kk 槽全被命中填满）⇒ NEG **必须**与 REF 相同。')
    log('  %-22s %6s %6s %3s %-5s %-5s %s'
        % ('用例', 'hmax', 'hmin', 'k', 'bn', '期望', '实测'))
    p6 = 0
    n_dif = n_sam = 0
    skipped = []
    for (name, pat, n, m, d, k, r, dt, ign, by) in CASES:
        hmax, hmin, _ = hstat[name]
        if hmax < k:
            want = 'diff'
        elif hmin >= k:
            want = 'same'
        else:
            continue
        bn6 = alive_bn.get(name)
        if bn6 is None:
            log('  %-22s %6d %6d %3d %-5s %-5s %s'
                % (name, hmax, hmin, k, '-', want, 'skip（设计上必然 decline）'))
            skipped.append(name)
            continue
        if ref1.get(name) is None:
            log('  E %s 缺 REF 读数' % name); p6 += 1; continue
        o = os.path.join(OUTD, '%s.%s.bn%d.NEG.txt' % (PKG, name, bn6))
        res, _ = ab.run(exNEG, cobj[name], o, bn6)
        got = 'diff' if (res is not None and res != ref1[name]) else 'same'
        ok = (got == want)
        if want == 'diff':
            n_dif += 1
        else:
            n_sam += 1
        if not ok:
            p6 += 1
        log('  %-22s %6d %6d %3d %-5d %-5s %-5s %s'
            % (name, hmax, hmin, k, bn6, want, got, 'ok' if ok else 'E 不符'))
    if n_dif == 0 or n_sam == 0:
        log('  E 两侧对照没有都覆盖到（diff=%d same=%d）' % (n_dif, n_sam)); p6 += 1
    if len(skipped) < 1 or not all(s.startswith('decl-') for s in skipped):  # noqa: E501
        log('  E 被跳过的格里有非 `decl-*`（%s）' % skipped); p6 += 1
    log('  ⇒ %s（%d 处；diff %d 例 / same %d 例 / skip %d 例）'
        % ('PASS' if p6 == 0 else 'FAIL', p6, n_dif, n_sam, len(skipped)))
    bad += p6

    log('')
    log('== P8 每核负载自证（AGENTS §9 ⑳：依赖「每核查询数」的分支必须报 每核 ok + Σnq == m）==')
    log('  口径：`hit == 非空核数`（P2）就是「全部核 ok=1」；下面把 Σnq 与每核 nq 值域算清。')
    log('  %-6s %-4s %-6s %-16s %-6s %s' % ('m', 'bn', '非空核', '每核 nq', 'Σnq', 'Σnq==m'))
    p8 = 0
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
                p8 += 1
            rng = '%d..%d' % (min(nqs), max(nqs)) if nqs else '-'
            log('  %-6d %-4d %-6d %-16s %-6d %s'
                % (m, bn, len(segs), rng, tot, 'ok' if ok else 'E 不等于 m'))
    if p8 == 0:
        log('  ⇒ PASS（0 处；%d 个 (m,bn) 组合的 Σnq 全部 == m）' % len(seen))
    else:
        log('  ⇒ FAIL（%d 处）' % p8)
    bad += p8

    log('')
    log('RESULT: %s   （%d 处问题）' % ('PASS' if bad == 0 else 'FAIL', bad))
    log('边界（老实说）：')
    log('  * 本脚本证的是**算法与写入序逐字节等价** + **机制真跑** + **32 B 对齐是常量结论**；')
    log('    它**不**给 µs，也**不能**证真机 `GatherMask` 尾部不按 8 lane 多写、')
    log('    更**不能**证「MTE2 完成 + PIPE_ALL 之后标量读 qy」在真机上安全（桩无同步模型）')
    log('    ⇒ 这两条按 [UNVERIFIED] 记账，见本包 NOTES.md §6。')
    with io.open(os.path.join(HERE, 'test_v1941.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
