# -*- coding: utf-8 -*-
""" [v1930-us4-novs] `SMALL_US == true` 专用门禁：`RadiusSmallDirect` 逐查询循环改写后的逐字节对拍。

## 为什么必须有这一道（与 `build/v1770_splitkey_smallus.py` 同一个理由）

凭空口的五道门禁（`_suite_vec` / `_suite_cells` / `_suite_seg` / `_gate` / `v1032_pc`）
**全部**通过 1 参/2 参包装、以 `SMALL_US = false` 调进内核
（`RadiusRunRange<DD, FP16>(a)` 的第三参默认 `false`）⇒
它们只证明**默认实例**（= 父包行为）没变，对本包唯一改动的那个实例 **`SMALL_US == true`
（`RadiusSmallDirect`）零覆盖**。而判题机上 µs 四格（c1/c2/c7/c8）跑的恰恰是 `SMALL_US == true`。

本脚本补这一道：同一份 kernel 编**三列**，逐字节对拍。

    REF = 不定义 `RADIUS_HAVE_VEC`              ⇒ 逐查询标量链（出厂路径，语义 oracle）
    B   = 定义 `RADIUS_HAVE_VEC`，`SMALL_US=false` ⇒ 父包行为（向量臂 + cells 臂）
    T   = 定义 `RADIUS_HAVE_VEC`，`SMALL_US=true`  ⇒ 本次改写的 `RadiusSmallDirect`（µs 档真身）

判据（**预登记**，跑之前就写死在这里）：

  P1 `REF == B == T` 逐字节，**每个用例 × 每个 bn**。
  P2 **机制真跑**：T 列里 `RadiusSmallDirect` 进入并返回 `true` 的次数
     `hit == 该 (m, bn) 划分下的非空核数`，且 `decl == 0`（除 `decl-*` 用例）。
     这一条是 §8.5 / §21 / §22 那三次"全绿但机制没跑"的防线：
     `RadiusSmallDirect` 的入口闸有 `n∈[64,2048] ∧ k∈(0,64] ∧ k%8==0 ∧ nq<=16 ∧ r>0`
     **外加 p0/p1 的 32 B 对齐闸**，任何一条不满足都会静默 decline ⇒ 全绿 + 零信息。
  P3 **32 B 对齐**：从源码里解析 UB 偏移表，逐条验 `% 32 == 0` / 用作张量基址的 `% 256 == 0`；
     再对每个用例验 `rowOff*4 % 32 == 0`、`kk*4 % 32 == 0`、`tot*8 % 32 == 0`、`nvu <= NB`。
  P4 **源码结构**（防回退）：循环体里**不许**再出现 `GatherMask(o1i[` / `(int64_t)selv` /
     `wr8` / 逐槽 `SetValue`；`PIPE_ALL` 在循环里**恰好 2 道且都在 `if (a.ignSame` 里**。
  P5 **覆盖率自证**：用 numpy 独立算每个用例的命中数 `h`，断言这张表里
     ① 有 `h == 0` 的格；② 有 `1 <= h < k` 的格（稀疏，尾部 -1 靠预填）；
     ③ 有 `h > k` 的格（超稠密，**旧实现会在这里写穿下一行**）；④ `k = 8/16/32/64` 全覆盖；
     ⑤ `D = 2/3` 全覆盖；⑥ `FP16/FP32` 全覆盖；⑦ `ignSame = 0/1` 全覆盖；⑧ `n = 64` 与 `n = 2048` 边界。

## 已知边界（不许当证据用）

* 这是**语义**对拍，**不是时间读数**。判题耗时一律 `[UNVERIFIED]`。
* 桩（`build/research/2dtile/shim2dt.h`）里的 `GatherMask` 只写 `w` 个元素
  （`for (i<calCount) if (mask) dst[w++] = src[i]`）⇒ 它**模拟不了**真机"按 8 lane / 32 B
  粒度落盘"的可能行为。本脚本能证的是「算法与写入序逐字节等价」，**不能**证
  「`GatherMask` 尾部不会多写 8 lane」。后者是硬件问题，已在 `NOTES.md` 里按 `[UNVERIFIED]` 记账。

用法：
    python -X utf8 -B build/v1930_novs/test_v1930.py [包名，默认 v1930-us4-novs] [bn ...]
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
PKG = argv[0] if argv else 'v1930-us4-novs'
BNS = [int(a) for a in argv[1:]] or [1, 20, 40]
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
    # ---- 稀疏 h<k：(x 线 + 偏移查询) ----
    ('sp-line-d2-k8',        'line',   128,  8, 2,  8, 0.5,   'f32', 0, 1),
    ('sp-line-d3-k16',       'line',   128,  8, 3, 16, 0.5,   'f32', 0, 1),
    ('sp-line-d2-k32-f16',   'line',   128,  8, 2, 32, 0.5,   'f16', 0, 1),
    ('sp-line-d3-k64-f16',   'line',   256,  8, 3, 64, 0.5,   'f16', 0, 1),
    # ---- 超稠密 h>k（旧实现写穿下一行的地方）----
    ('dn-all-d2-k8',         'allhit',  64,  8, 2,  8, 100.0, 'f32', 0, 1),
    ('dn-all-d3-k16',        'allhit',  64,  8, 3, 16, 100.0, 'f32', 0, 1),
    ('dn-all-d2-k32-f16',    'allhit',  64,  8, 2, 32, 100.0, 'f16', 0, 1),
    ('dn-all-d3-k64-f16',    'allhit',2048,  8, 3, 64, 100.0, 'f16', 0, 1),
    ('dn-all-d2-k64-n2048',  'allhit',2048, 16, 2, 64, 100.0, 'f32', 0, 1),
    # ---- 零命中 h==0 ----
    ('zh-d2-k8',             'nohit', 128,  8, 2,  8, 0.5,   'f32', 0, 1),
    ('zh-d3-k16-f16',        'nohit', 128,  8, 3, 16, 0.5,   'f16', 0, 1),
    # ---- 中密度（h 与 k 交叉）----
    ('mx-grid-d2-k32',       'grid',  1024, 16, 2, 32, 0.5,   'f32', 0, 1),
    ('mx-grid-d3-k16-f16',   'grid',  1024, 16, 3, 16, 0.5,   'f16', 0, 1),
    # ---- ignSame = 1（y 与 x 同一份点集）----
    ('ign-dn-d2-k8',         'sameall', 64, 64, 2,  8, 100.0, 'f32', 1, 1),
    ('ign-dn-d3-k16',        'sameall', 64, 64, 3, 16, 100.0, 'f32', 1, 1),
    ('ign-sp-d2-k16',        'sameline',128,128, 2, 16, 1.2,  'f32', 1, 1),
    ('ign-sp-d2-k32-f16',    'sameline',128,128, 2, 32, 1.2,  'f16', 1, 1),
    ('ign-zh-d3-k8-f16',     'sameline', 64, 64, 3,  8, 0.4,  'f16', 1, 1),
    # ---- 判题形状近似：c1（m=75、D=3、k=64、fp32、单批）----
    ('c1like-d3-k64-m75',    'grid',  2048, 75, 3, 64, 0.5,   'f32', 0, 1),
    # ---- c8 形状：bx==1 但 by>1（`seg == true` 走 Gate 的 `a.bx == 1` 那条腿）----
    ('c8like-d2-f16-by2',    'grid',   512, 16, 2, 64, 0.5,   'f16', 0, 2),
    ('c8like-d3-f16-by3',    'grid',   512, 24, 3, 16, 0.5,   'f16', 0, 3),
    # ---- 入口闸反例：n=32 < 64 ⇒ 必须 decline，且输出仍与标量链逐字节相同 ----
    ('decl-n32-k8',          'line',    32,  8, 2,  8, 0.5,   'f32', 0, 1),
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


def expect_counts(m, bn, n, k, r):
    """`hit`/`decl` 的**预登记**期望值（与内核入口闸逐条对应）。"""
    segs = [(a, b) for a, b in core_split(m, bn) if a < b]
    nqmax = max((b - a) for a, b in segs) if segs else 0
    alive = (n >= 64 and n <= 2048 and 0 < k <= 64 and (k % 8) == 0
             and r > 0.0 and nqmax <= 16)
    return (len(segs), 0, nqmax, True) if alive else (0, max(1, len(segs)), nqmax, False)


# =====================================================================
# 1. 拼 TU（三列 + 插桩）
# =====================================================================
INSERT = '''
// [v1930] 本脚本私有的插桩：只数 `RadiusSmallDirect` 的进入次数，不改任何语义。
static long long v1930_hit  = 0;
static long long v1930_decl = 0;
#include <cstdlib>
#include <malloc.h>
#include <new>
template <class T> struct V1930Al64 {
    typedef T value_type;
    V1930Al64() = default;
    template <class U> V1930Al64(const V1930Al64<U> &) {}
    T *allocate(std::size_t n) {
        void *p = _aligned_malloc(n * sizeof(T) + 64, 64);
        if (!p) { throw std::bad_alloc(); }
        return (T *)p;
    }
    void deallocate(T *p, std::size_t) { _aligned_free(p); }
};
template <class A, class B> bool operator==(const V1930Al64<A> &, const V1930Al64<B> &) { return true; }
template <class A, class B> bool operator!=(const V1930Al64<A> &, const V1930Al64<B> &) { return false; }
'''

CALL = '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CALL_X = ('        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1))'
          ' { ++v1930_hit; return; } ++v1930_decl;')

DRV_ALLOC = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_ALLOC_X = ('    std::vector<int64_t, V1930Al64<int64_t> > big((size_t)(2 * E + 2 * PAD), 424242);')
DRV_ST3 = ('    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",\n'
           '            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);')
DRV_ST3_X = DRV_ST3 + ('\n    fprintf(stderr, "V1930 hit=%lld decl=%lld\\n", v1930_hit, v1930_decl);')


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
        '// 自动生成，勿手改（build/v1930_novs/test_v1930.py）  %s  col=%s' % (PKG, col),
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
                if n > 2048:
                    log('  E %s n=%d > NB=2048（tmp 容量不足）' % (name, n)); bad += 1
    log('  ⇒ %s（%d 处）' % ('PASS' if bad == 0 else 'FAIL', bad))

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
    m = re.search(r'V1930 hit=(\d+) decl=(\d+)', err or '')
    return (int(m.group(1)), int(m.group(2))) if m else (-1, -1)


def main():
    log('=' * 100)
    log('[v1930-us4-novs] `SMALL_US == true` / `RadiusSmallDirect` 逐查询循环改写 —— 四列逐字节对拍（含负向对照）')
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
    for (name, pat, n, m, d, k, r, dt, ign, by) in CASES:
        c = build_case(name, pat, n, m, d, k, r, dt, ign, by)
        cobj[name] = c
        hmax, hmin, hmean = hit_stats(c)
        hstat[name] = (hmax, hmin, k)
        alive_bn[name] = next((b for b in BNS if expect_counts(m, b, n, k, r)[3]), None)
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
            outs, thr = {}, {}
            for col, exe in (('REF', exREf), ('B', exB), ('T', exT)):
                o = os.path.join(OUTD, '%s.%s.bn%d.%s.txt' % (PKG, name, bn, col))
                res, err = ab.run(exe, c, o, bn)
                outs[col] = res
                thr[col] = parse_cnt(err)
            eh, ed, nqmax, alive = expect_counts(m, bn, n, k, r)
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
    log('  口径：在**该用例最先满足入口闸的那个 bn** 上跑（机制真跑的最小 bn），bn=1 会把 nq>16 的格退化成 decline。')
    log('  预登记：`hmax < k`（尾部 [h,kk) 真有空格）⇒ NEG **必须**与 REF 不同；')
    log('          `hmin >= k`（kk 槽全被命中填满）⇒ NEG **必须**与 REF 相同。')
    log('  %-24s %6s %6s %-5s %-5s %-5s %s'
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
    if len(skipped) != 1 or not skipped[0].startswith('decl'):
        log('  E 被跳过的格不是恰好那一个 `decl-*`（%s）' % skipped); p6 += 1
    log('  ⇒ %s（%d 处；diﬀ %d 例 / same %d 例 / skip %d 例）'
        % ('PASS' if p6 == 0 else 'FAIL', p6, n_dif, n_sam, len(skipped)))
    bad += p6

    log('')
    log('== P7 每核负载自证（AGENTS §9 ⑳：依赖「每核查询数」的分支必须报 每核 ok=0/1 + Σnq == m）==')
    log('  口径：`hit == 非空核数` 就是「全部核 ok=1」；下面另把 Σnq 与 每核 nq 值域算清。')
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
    log('  * 本脚本证的是**算法与写入序逐字节等价** + **机制真跑** + **32 B 对齐是常量结论**；')
    log('    它**不**给 µs，也**不能**证真机 `GatherMask` 尾部不按 8 lane 多写（见 NOTES.md [UNVERIFIED]）。')
    with io.open(os.path.join(HERE, 'test_v1930.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
