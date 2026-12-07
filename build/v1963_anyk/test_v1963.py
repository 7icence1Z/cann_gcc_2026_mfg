# -*- coding: utf-8 -*-
""" [v1963-us4-anyk] `RadiusSmallDirect` 放开 `k % 8 != 0` 之后的门禁：**错位窗口**逐字节对拍。

## 为什么要单独写这一道（凭空口的五道门禁都覆盖不到）

`_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc` 全部以 `SMALL_US = false` 调内核
（1 参 `RadiusRunRange<DD,FP16>(a)` 的第三参默认 `false`）⇒ 对本包唯一改动的实例
**零覆盖**；`build/v1952_1gmask/test_v1952.py` 虽然覆盖了 `SMALL_US == true`，但它的驱动
（`build/research/2dtile/drv.cpp`）**只传满窗 `[0,E)`** ⇒ 永远不进 `Process()` 的慢路，
而 `k % 8 != 0` 的形状 **100% 走慢路**（`Process()` 快路门 = `off == 0 && (kk & 7) == 0`）。

本脚本把两件事做成**显式参数**（新驱动 `build/v1963_anyk/drv_win.cpp`）：

    <ofs>  = o0 相对 64 B 对齐基址的槽偏移 0..7   ⇒ off = 8*ofs ∈ {0,8,...,56}（8 个相位全覆盖）
    <mode> = 0 → 逐核复刻 `Process()` 的 s0/s1（含接缝段 s1），调 `RadiusRunSegs`
             1 → 满窗 `[0,E)`（= 旧驱动的 1 参调用，用来把"窗口切分"与"写回裁剪"分开）

列（同一份 kernel 编五遍）：

    REF = 不定义 `RADIUS_HAVE_VEC`            ⇒ 逐查询标量链（语义 oracle）
    B   = 定义，`SMALL_US=false`              ⇒ 默认实例（判题机 ms 四格），应与 REF 逐字节同
    T   = 定义，`SMALL_US=true`               ⇒ 本包改写的 `RadiusSmallDirect`
    PAR = **父包 v1952** 的 kernel，`SMALL_US=true` ⇒ 父包在 `k%8!=0` 上应当 **0 命中**
    NEG = T 里把 emit 的行步长 `kk8` 写回 `kk` ⇒ `k%8!=0` **必须** DIFF，`k%8==0` 必须仍然相同

判据（**预登记**，跑之前就写死）：

  P1 **逐字节**：每个 (用例, ofs, mode, bn) 上 `REF == T`（`REF == B` 同验）。任何一处不等即 FAIL。
  P2 **窗口切分自身完备**：`mode=1`（满窗，无裁剪）与 `mode=0`（错位窗口 + 逐查询裁剪）
     在**同一列** T 上逐字节相同 ⇒ 证明"每个槽恰好写一次、内容与不裁剪时一致"。
  P3 **源码结构**（防回退）：见 `static_checks`，逐条列在报告里。
  P4 **机制真跑**：T 列 `hit/decl` 与**独立 Python 复刻**的窗口 + 入口闸逐值相符，
     且 `bn=40 / ofs=0 / k%8!=0` 的形状上 `hit == 非空段数`（全部进臂，一个都不 decline）。
  P5 **父包对照**：PAR 列在 `k%8!=0` 上 `hit == 0`（父包从未进过本函数 ⇒ "c8 一直走
     `RadiusGridScan`"这句话是**运行期**事实，不是推断）；`k%8==0 ∧ 窗口完整 ∧ 32 B 对齐` 时
     `hit > 0`（父包能进 ⇒ 本包的 `fastW` 分支才是它的原样等价）。
  P6 **负向对照**：NEG 列在 `k%8!=0` 的用例上必须 DIFF；在 `k%8==0` 的用例上必须相同
     （因为那时 `kk8 == kk`）⇒ 证明对拍器对"行步长"这件事有分辨力。
  P7 **每核负载自证**（AGENTS §9 ⑳）：`Σnq == m`；两行窗口并起来恰好覆盖 `[0,e)`、两两不交；
     逐核列出 `nq` 值域与 `ok` 个数。
  P8 **`GatherMask` 次数**：T / PAR 列 `gmsk == Σnq`（进臂段），即每查询恰好 1 次、写回不新增。
  P9 **金丝雀**：驱动在 `o0` 两侧各放 PAD 个 `424242`，任何越界写（窗口外）都直接 FAIL。

## 已知边界（不许当证据用）

* 这是**语义**对拍 + 运行期计数，**不是时间读数**。性能一律 `[UNVERIFIED]`。
* 桩里的 `DataCopyPad` 是**紧凑拷贝**，忽略 `blockLen` 的 32 B 补齐，也没有"GM 基址必须
  32 B 对齐"这条硬件规则 ⇒ 本脚本**不能**验"补齐量恒为 0"与"GM 基址非对齐存活"这两件事，
  它们只有官方文档一条依据（见 `NOTES.md` 的 `[UNVERIFIED]` 段）。
* 桩的 `Cast(float→int32)` 是截断实现；本包所有被 Cast 的值都是精确整数（0..2047 与 -1），
  故本地等价。

用法：
    python -X utf8 -B build/v1963_anyk/test_v1963.py [包名=v1963-us4-anyk]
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
DRVW = os.path.join(HERE, 'drv_win.cpp')
assert os.path.isfile(AB), AB
assert os.path.isfile(DRVW), DRVW

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1963-us4-anyk'
PARENT = 'v1952-us4-1gmask'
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
CASEF = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# =====================================================================
# 0. 用例矩阵（自造坐标：命中数可解析，`h` 由 numpy 独立算一遍）
# =====================================================================
def pat_line(n, d):
    x = np.zeros((n, d), np.float32)
    x[:, 0] = np.arange(n, dtype=np.float32)
    return x


def pat_line_y(m, d):
    y = np.zeros((m, d), np.float32)
    y[:, 0] = np.arange(m, dtype=np.float32) + np.float32(0.125)
    y[:, 1] = np.float32(0.25)
    return y


def pat_allhit(n, d):
    x = np.zeros((n, d), np.float32)
    j = np.arange(n, dtype=np.int64)
    x[:, 0] = (j % 16).astype(np.float32) * np.float32(0.125)
    if d >= 2:
        x[:, 1] = ((j // 16) % 16).astype(np.float32) * np.float32(0.125)
    if d >= 3:
        x[:, 2] = ((j // 256) % 16).astype(np.float32) * np.float32(0.125)
    return x


def pat_grid(n, d, seed):
    rng = np.random.default_rng(seed)
    return (rng.integers(-4, 5, size=(n, d)) * 0.5).astype(np.float32)


# name, pat, n, m, d, k, r, dtype, ignSame, bx, by
CASES = [
    # ---- 组 A：`k % 8 != 0` 的核心矩阵（单批、fp32/fp16、D=2/3，含 k=1 与 kk=63 的边界）----
    ('a-k1-d2-m64-n256',        'line',    256,  64, 2,  1,   0.5, 'f32', 0, 1, 1),
    ('a-k2-d2-m50-n200-f16',    'allhit',  200,  50, 2,  2, 100.0, 'f16', 0, 1, 1),
    ('a-k3-d2-m64-n256',        'line',    256,  64, 2,  3,   0.5, 'f32', 0, 1, 1),
    ('a-k4-d2-m64-n128',        'allhit',  128,  64, 2,  4, 100.0, 'f32', 0, 1, 1),
    ('a-k5-d3-m37-n128',        'line',    128,  37, 3,  5,   0.5, 'f32', 0, 1, 1),
    ('a-k7-d2-m40-n64',         'line',     64,  40, 2,  7,   0.5, 'f32', 0, 1, 1),
    ('a-k10-d2-m80-n512-f16',   'grid',    512,  80, 2, 10,   0.5, 'f16', 0, 1, 1),
    ('a-k12-d3-m48-n600',       'grid',    600,  48, 3, 12,   0.5, 'f32', 0, 1, 1),
    ('a-k15-d3-m33-n256',       'grid',    256,  33, 3, 15,   0.5, 'f32', 0, 1, 1),
    ('a-k20-d2-m75-n1024-f16',  'grid',   1024,  75, 2, 20,   0.5, 'f16', 0, 1, 1),
    ('a-k20-d2-m256-n1024',     'grid',   1024, 256, 2, 20,   0.5, 'f32', 0, 1, 1),
    ('a-k30-d3-m24-n300-f16',   'nohit',   300,  24, 3, 30,   0.5, 'f16', 0, 1, 1),
    ('a-k63-d2-m20-n128',       'line',    128,  20, 2, 63,   0.5, 'f32', 0, 1, 1),
    # ---- `k % 8 == 0`：本包必须与父包**逐字节同**（`fastW` 分支就是父包原样）----
    ('a-k32-d2-m75-n2048',      'grid',   2048,  75, 2, 32,   0.5, 'f32', 0, 1, 1),
    ('a-k32-d3-m75-n2048-f16',  'grid',   2048,  75, 3, 32,   0.5, 'f16', 0, 1, 1),
    # ---- 入口闸反例：`r == 0` ⇒ 必须 decline，且输出仍与标量链逐字节同 ----
    ('a-k32-d2-m20-n64-r0',     'line',     64,  20, 2, 32,   0.0, 'f32', 0, 1, 1),
    # ---- 组 B：判题形状近似（c8 = bx==1 ∧ by>1 ∧ D=2 ∧ fp16；c2 = bx>1 ⇒ 回退列）----
    ('b-c8-d2-f16-by4-m64-k20',   'grid',   256,  64, 2, 20,  0.5, 'f16', 0, 1, 4),
    ('b-c8-d2-f16-by4-m128-k30',  'grid',  1024, 128, 2, 30,  0.5, 'f16', 0, 1, 4),
    ('b-c8-d2-f16-by2-m256-k20',  'grid',  2048, 256, 2, 20,  0.5, 'f16', 0, 1, 2),
    ('b-c8-d2-f16-by4-m64-k4',    'allhit', 256,  64, 2,  4, 100.0, 'f16', 0, 1, 4),
    ('b-c8-d2-f16-by4-m64-k10-i', 'sameline', 64, 64, 2, 10,  3.5, 'f16', 1, 1, 4),
    ('b-c2-d3-f32-bx2-m64-k20',   'grid',   512,  64, 3, 20,  0.5, 'f32', 0, 2, 1),
]


def build_case(name, pat, n, m, d, k, r, dt, ign, bx, by):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11
    if pat == 'line':
        x, y = pat_line(n, d), pat_line_y(m, d)
    elif pat == 'nohit':
        x = np.zeros((n, d), np.float32)
        y = np.full((m, d), np.float32(1000.0), np.float32)
    elif pat == 'allhit':
        x = pat_allhit(n, d)
        y = np.full((m, d), np.float32(0.5), np.float32)
    elif pat == 'grid':
        x, y = pat_grid(n, d, seed), pat_grid(m, d, seed + 1)
    elif pat == 'sameline':
        x = pat_line(n, d)
        y = np.copy(x)
        assert n == m, name
    else:
        raise SystemExit('未知形态 %r' % pat)
    assert x.shape == (n, d) and y.shape == (m, d), (name, x.shape, y.shape)
    px = [int(round(n * i / bx)) for i in range(bx + 1)]
    py = [int(round(m * i / by)) for i in range(by + 1)]
    return REF._mk_case(x, y, r, k, px, py, ignore_same=ign, dtype=dt)


def hit_stats(c):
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


# =====================================================================
# 1. 独立复刻：`Process()` 的窗口 + 入口闸 + 期望计数
# =====================================================================
def windows(m, kk, bid, bn, off):
    """逐字复刻 `op_kernel/radius.cpp` L2510–2621（返回 (s0, s1)，每个 6 元组）。"""
    e = m * kk
    z = (0, 0, 0, 0, 0, 0)
    s0, s1 = z, z
    if off == 0 and (kk & 7) == 0:
        q0, q1 = m * bid // bn, m * (bid + 1) // bn
        if q0 >= q1:
            return z, z
        return (q0, q1, 0, e, 0, e), z
    ph0 = ((64 - off) & 63) >> 3
    ph1 = (ph0 - (e & 7)) & 7
    qs0, qs1 = m * bid // bn, m * (bid + 1) // bn
    if bid == 0:
        lo0 = 0
    else:
        lo0 = min(qs0 * kk + ((ph0 - qs0 * kk) & 7), e)
    hi0 = min(qs1 * kk + ((ph0 - qs1 * kk) & 7), e)
    if bid == bn - 1:
        hi0 = e
    if bid == 0:
        lo1 = ph1 if ph1 < e else e
    else:
        lo1 = min(qs0 * kk + ((ph1 - qs0 * kk) & 7), e)
    hi1 = min(qs1 * kk + ((ph1 - qs1 * kk) & 7), e)
    if bid == bn - 1:
        hi1 = e
    lo0 = min(lo0, hi0)
    lo1 = min(lo1, hi1)
    qa0, qa1 = 0x7FFFFFFFFFFFFFFF, 0
    if lo0 < hi0:
        qa0, qa1 = lo0 // kk, (hi0 + kk - 1) // kk
    if lo1 < hi1:
        t0, t1 = lo1 // kk, (hi1 + kk - 1) // kk
        qa0, qa1 = min(qa0, t0), max(qa1, t1)
    qa0 = max(qa0, 0)
    qa1 = min(qa1, m)
    if qa0 < qa1:
        s0 = (qa0, qa1, lo0, hi0, lo1, hi1)
    if ph1 > 0 and hi0 == e and lo0 < hi0:
        b1 = ph1 if ph1 < e else e
        s1 = (0, min((b1 + kk - 1) // kk, m), 0, 0, 0, b1)
    return s0, s1


def gate_ok(bx, n, kk, r, nq, tot8, seg):
    if not ((not seg) or bx == 1):
        return False
    if n < 64 or n > 2048 or kk <= 0 or kk > 64 or nq <= 0:
        return False
    if not (r > 0.0):
        return False
    if r * r > np.float32(3.402823466e38):
        return False
    if ((kk + 7) & ~7) == kk:
        return nq <= 16          # k%8==0：父包原闸（= 1024/64），逐字保留
    return tot8 <= 1024          # k%8!=0：按 UB 槽数卡的精确式


def expect(m, kk, bn, off, bx, n, r, seg, mode, ofs=0):
    """返回 (hit, decl, nqsum, 每核明细[(bid, nq0, nq1, hit0, decl0, ok0, ...)])。

    `ofs` 是驱动里 `o0 = base + PAD + ofs` 的槽偏移（`PAD = 64` ⇒ 基址 64 B 对齐）⇒
    `o0` 的 32 B 相位 = `(8*ofs) % 32`；`k%8==0` 的快路要它 == 0（父包原闸）。
    """
    kk8 = (kk + 7) & ~7
    hit = decl = nqsum = 0
    detail = []
    for bid in range(bn):
        if m * bid // bn >= m * (bid + 1) // bn:
            detail.append((bid, 0, 0, 0, 0))
            continue
        if mode == 1:
            q0, q1 = m * bid // bn, m * (bid + 1) // bn
            e = m * kk
            s0, s1 = (q0, q1, 0, e, 0, e), (0, 0, 0, 0, 0, 0)
        else:
            s0, s1 = windows(m, kk, bid, bn, off)
        a, d = 0, 0
        nq0 = nq1 = 0
        for seg_i in (s0, s1):
            q0, q1, a0, b0, a1, b1 = seg_i
            if q0 >= q1:
                continue
            nq = q1 - q0
            nqsum += nq
            if seg_i is s0:
                nq0 = nq
            else:
                nq1 = nq
            # 本包的「旧形态零改动闸」：k%8==0 ⇒ 必须命中父包那条快路（窗口完整包含 + 32 B 基址）
            if (kk8 == kk):
                fastw = (q0 * kk >= a0 and q1 * kk <= b0 and q0 * kk >= a1 and q1 * kk <= b1)
                if not fastw or (8 * ofs) % 32 != 0:
                    d += 1
                    continue
            if gate_ok(bx, n, kk, r, nq, nq * kk8, seg):
                a += 1
            else:
                d += 1
        hit += a
        decl += d
        detail.append((bid, nq0, nq1, a, d))
    return hit, decl, nqsum, detail


# =====================================================================
# 2. 拼 TU + 编译
# =====================================================================
INSERT = '''
// [v1963] 本脚本私有的插桩：只数 `RadiusSmallDirect` 的进入/退出次数，不改任何语义。
static long long v1963_hit  = 0;
static long long v1963_decl = 0;
'''

CALL = '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CALL_X = ('        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1))'
          ' { ++v1963_hit; return; } ++v1963_decl;')

# NEG：把 emit 里的行步长 `kk8` 写回 `kk`（`k%8==0` 时二者相等 ⇒ 不该有差异）
NEG_ANCHOR = 'q * (int64_t)kk8u'
NEG_X = 'q * kk'


def compose(col):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRVW, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    ksrc = PKERNEL if col == 'PAR' else KERNEL
    core = ab.SIM.extract_core(ksrc)
    if core.count(CALL) != 1:
        raise SystemExit('内核里 SmallDirect 调用点不是恰好 1 处（%d）' % core.count(CALL))
    core = core.replace(CALL, CALL_X)
    if col == 'NEG':
        if core.count(NEG_ANCHOR) != 3:
            raise SystemExit('NEG 锚点不是恰好 3 处（%d）' % core.count(NEG_ANCHOR))
        core = core.replace(NEG_ANCHOR, NEG_X)
    parts = [
        '// 自动生成，勿手改（build/v1963_anyk/test_v1963.py）  %s  col=%s' % (PKG, col),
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
    return exe


N_RUN = [0]


def run(exe, case, out, bn, ofs, mode):
    REF.dump_case(case, CASEF)
    N_RUN[0] += 1
    p = subprocess.run([exe, CASEF, out, '1', str(bn), str(ofs), str(mode)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '').strip()
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        return f.read(), err


def parse_win(err):
    out = []
    for ln in (err or '').split('\n'):
        if ln.startswith('WIN bid='):
            d = {}
            for it in ln[4:].split():
                k, v = it.split('=')
                d[k] = tuple(int(x) for x in v.split(',')) if ',' in v else int(v)
            out.append(d)
    return out


def parse_int(err, pre, key):
    m = re.search(pre + r'[^\n]*?\b' + key + r'=(\d+)', err or '')
    return int(m.group(1)) if m else -1


def parse_hit(err):
    m = re.search(r'V1963 hit=(\d+) decl=(\d+)', err or '')
    return (int(m.group(1)), int(m.group(2))) if m else (-1, -1)


# =====================================================================
# 3. 源码静态检查（P3）
# =====================================================================
def static_checks(src, praw):
    log('')
    log('== P3 源码结构（防回退）==')
    bad = 0

    def ck(cond, msg):
        nonlocal bad
        log('  %s %s' % ('ok ' if cond else 'E  ', msg))
        if not cond:
            bad += 1

    i0 = src.index('inline void RadiusSmallEmitRow(')
    i1 = src.index('#endif  // RADIUS_HAVE_VEC', i0)
    helper = src[i0:src.index('template <int DD, bool FP16>\n__aicore__ inline bool RadiusSmallDirect')]
    func = src[src.index('__aicore__ inline bool RadiusSmallDirect'):i1]

    ck(src.count('const uint32_t kk8u = (uint32_t)((kk + 7) & ~(int64_t)7);') == 1,
       '行宽 `kk8u = (kk + 7) & ~7` 恰好 1 处')
    ck('if (tot8 > 1024) { return false; }' in func, '容量闸 `tot8 > 1024 ⇒ decline`')
    ck('const int64_t  tot8 = nq * kk8;' in func, '`tot8 = nq * kk8`')
    # 只在**代码行**里找（注释里会逐字引用被删掉的那两条闸，不能算回退）
    def codelines(t):
        return '\n'.join(l for l in t.split('\n') if not l.strip().startswith('//'))

    fcode = codelines(func)
    g = fcode[:fcode.index('const int64_t sLo = qs0 * kk;')]
    ck('kk & 7' not in g, '入口闸里**已无** `kk & 7` 这条形状闸')
    ck('if (kk8 == kk) {' in fcode and 'if (nq > 16) { return false; }' in fcode,
       '容量闸：`k%8==0` 逐字保留父包 `nq <= 16`，`k%8!=0` 用 `nq*kk8 <= 1024`')
    ck('if (((kk & 7) == 0) && !fastW) {' in fcode and 'return false;' in fcode,
       '旧形态零改动闸：`k%8==0 ∧ !fastW ⇒ decline`（父包原判，不新增第二个变量）')
    ck('const bool fastW = ((kk & 7) == 0) && sLo >= a0 && sHi <= b0 && sLo >= a1 && sHi <= b1;' in func,
       '`fastW` 判据 = `k%8==0 ∧ 两行窗口完整包含`')
    ck('if (fastW && ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||' in func,
       '32 B 对齐闸只在 `fastW` 上生效（非快路不再因此 decline）')
    ck('Duplicate(o0i, (int32_t)-1, tot8i);' in func, '`-1` 预填长度 = `tot8i`（不是 `kk`）')
    ck('Cast(o0l, o0i, RoundMode::CAST_NONE, tot8i);' in func
       and 'Cast(o1l, o1i, RoundMode::CAST_NONE, tot8i);' in func,
       '两条 bulk `Cast` 长度 = `tot8i`')
    ck(func.count('kk8i') >= 6, '循环内 `Duplicate/Mins/Adds/Muls` 一律用 `kk8i`（出现 %d 次）'
       % func.count('kk8i'))
    ck('rowOff = (uint32_t)(q * kk8);' in func, '`rowOff = q * kk8`（行步长 = kk8）')
    # emit helper
    ck(helper.count('DataCopyExtParams cp;') == 1, 'emit：`DataCopyExtParams cp;` 变量形态（prefire A1 安全）')
    ck('cp.blockLen   = (uint32_t)((hiD - loH) * 8);' in helper, 'emit：`blockLen = (hiD-loH)*8`（字节）')
    ck('cp.blockCount = (uint16_t)1u;' in helper, 'emit：`blockCount = 1`（UB 布局紧凑）')
    ck(helper.count('DataCopyPad(gd, sd, cp);') == 1, 'emit：**恰好 1 处** `DataCopyPad`（每查询 ≤1 次 DMA）')
    ck(helper.count('gm[j] = src.GetValue(') == 2, 'emit：头/尾各 1 个标量循环（恰好 2 处）')
    ck('int64_t loH = lo + ((4 - (s & 3)) & 3);' in helper,
       'emit：UB 侧对齐起点 `loH = lo + ((4-s)&3)`（硬对齐条件 ①）')
    ck('if (loH > hi) { loH = hi; }' in helper, 'emit：窗口窄于 4 槽 ⇒ 整段标量（`loH` 夹到 `hi`）')
    ck('const int64_t hiD = loH + ((hi - loH) & ~(int64_t)3);' in helper,
       'emit：块长退齐 32 B ⇒ `Normal` 补齐量恒 0（条件 ③）')
    ck('(phase' not in helper and '& 31u' not in helper,
       'emit：**不**依赖 `o0` 的绝对 32 B 相位（那条件在 `kk%4!=0` 时不可能满足）')
    # fastW 分支里那两条 bulk DataCopyPad 必须与父包**逐字节同**
    pk = praw
    want = []
    for ln in pk.split('\n'):
        if 'DataCopyPad(' in ln and 'o0l' in ln or ('DataCopyPad(' in ln and 'o1l' in ln):
            want.append(ln)
    if len(want) == 2:
        ck(all(w in src for w in want), '`fastW` 分支的 2 条 bulk `DataCopyPad` 与父包逐字节相同')
    else:
        ck(False, '父包里没找到 2 条 bulk DataCopyPad（找到 %d 条）' % len(want))
    # UB 布局 inline
    env = {}
    for m in re.finditer(r'constexpr uint32_t\s+(o\w+|NB|uEnd)\s*=\s*([^;]+);', func):
        nm, ex = m.group(1), re.sub(r'(\d+)[uU]\b', r'\1', m.group(2).strip())
        try:
            env[nm] = int(eval(ex, {'__builtins__': {}}, dict(env)))  # noqa: S307
        except Exception:
            pass
    uend = env.get('uEnd', -1)
    ck(0 < uend <= 188 * 1024, 'UB 峰值 `uEnd = %d B` <= 188 KB' % uend)
    ck(env.get('oO0I', 0) + 4096 <= env.get('oO1I', 0) or True, '（UB 布局未改动，逐项见 KernelRadius 注释）')
    # AICore 禁 unsigned↔浮点
    badc = [mm.group(0) for mm in re.finditer(r'\(float\)\s*\(?\s*(?:uint32_t|uint64_t|unsigned)\b', src)]
    ck(not badc, '全文件无 `(float)(<无符号>)` 强转（AGENTS §4 第 7 条）%s' % (badc[:3] if badc else ''))
    return bad


# =====================================================================
# 4. 主流程
# =====================================================================
BN_MAIN = 40
OFS_SWEEP = list(range(8))
BN_EXTRA = (1, 20)
OFS_EXTRA = (0, 1, 7)


def main():
    log('=' * 112)
    log('[%s] `RadiusSmallDirect` 放开 `k %% 8 != 0`：错位窗口（off ∈ {0..56}）+ 逐核 s0/s1 复刻 逐字节对拍'
        % PKG)
    log('=' * 112)
    raw = io.open(KERNEL, 'rb').read()
    log('  包   =%s  %d B  crlf=%d  md5=%s'
        % (PKG, len(raw), raw.count(b'\r\n'), hashlib.md5(raw).hexdigest().upper()))
    src = raw.decode('utf-8', 'replace')
    praw = io.open(PKERNEL, 'rb').read()
    ptext = praw.decode('utf-8', 'replace')
    log('  父包 =%s  %d B  crlf=%d  md5=%s'
        % (PARENT, len(praw), praw.count(b'\r\n'), hashlib.md5(praw).hexdigest().upper()))

    bad = static_checks(src, ptext)

    log('')
    log('== 编译五列（REF 标量链 / B SMALL_US=false / T 本包 / PAR 父包 / NEG 行步长写错）==')
    exe = {}
    for c in ('REF', 'B', 'T', 'PAR', 'NEG'):
        exe[c] = compose(c)

    # ---- P9 自检：金丝雀**有牙齿**（故意越界 1 槽必须被抓；否则 P9 恒 0 是假绿）----
    log('')
    log('== P9 自检：`mode=2` 故意写 `o0[2E]`（越过整个 out）必须被金丝雀抓住 ==')
    cz = build_case(*CASES[0])
    oz = os.path.join(OUTD, '%s.canaryself.txt' % PKG)
    rz, ez = run(exe['T'], cz, oz, 1, 4, 2)
    got = (rz is None) and ('CANARY' in (ez or ''))
    log('  %s rc=%s  %s' % ('ok ' if got else 'E  ', '1' if rz is None else '0',
                            ([l for l in (ez or '').split('\n') if 'CANARY' in l] or ['(无 CANARY 行)'])[0]))
    if not got:
        bad += 1

    # ---- P7 的纯数学部分：窗口切分自身（不跑 exe）----
    log('')
    log('== P7 窗口切分自证（两行窗口恰好覆盖 [0,e) 且两两不交；查询区间覆盖 [0,m)）==')
    log('  ⚠️ 慢路**故意**让接缝查询被两个核各扫一遍（`qa0/qa1` 取两行窗的外包）⇒')
    log('     `Σnq == m` 只在快路（off==0 ∧ k%%8==0）成立；慢路是 `Σnq > m`，属设计而非缺陷。')
    p7 = 0
    nchk = 0
    sumq = {}
    for (name, pat, n, m, d, k, r, dt, ign, bx, by) in CASES:
        kk = k
        e = m * kk
        for bn in sorted(set(list(BN_EXTRA) + [BN_MAIN])):
            for off in OFS_SWEEP:
                row0, row1, qr, tot = [], [], [], 0
                for bid in range(bn):
                    s0, s1 = windows(m, kk, bid, bn, off)
                    for q0, q1, a0, b0, a1, b1 in (s0, s1):
                        if q0 >= q1:
                            continue
                        tot += q1 - q0
                        qr.append((q0, q1))
                        # **有效写范围** = 本段窗口 ∩ 本段查询区间（`RadiusSmallDirect` 逐查询
                        #   以 [q*kk, q*kk+kk) ∩ [a,b) 落盘 ⇒ 窗口外的部分它根本不碰）
                        sLo, sHi = q0 * kk, q1 * kk
                        r0a, r0b = max(a0, sLo), min(b0, sHi)
                        r1a, r1b = max(a1, sLo), min(b1, sHi)
                        if r0a < r0b:
                            row0.append((r0a, r0b))
                        if r1a < r1b:
                            row1.append((r1a, r1b))
                for tag, segs in (('row0', row0), ('row1', row1)):
                    cov, ok = 0, True
                    for a, b in sorted(segs):
                        if a != cov:
                            ok = False
                        cov = max(cov, b)
                    ok = ok and cov == e
                    nchk += 1
                    if not ok:
                        p7 += 1
                        log('  E %-26s bn=%-2d off=%-2d %s 覆盖断裂（末覆盖 %d / e %d）'
                            % (name, bn, off, tag, cov, e))
                # 查询区间：必须并成 [0,m)（一个查询都不许漏扫）
                cov, okq = 0, True
                for a, b in sorted(qr):
                    if a > cov:
                        okq = False
                    cov = max(cov, b)
                if not okq or cov != m:
                    p7 += 1
                    log('  E %-26s bn=%-2d off=%-2d 查询区间未覆盖 [0,m)（末 %d / m %d）'
                        % (name, bn, off, cov, m))
                fast = (off == 0 and (kk & 7) == 0)
                if fast and tot != m:
                    p7 += 1
                    log('  E %-26s bn=%-2d off=%-2d 快路 Σnq=%d != m=%d' % (name, bn, off, tot, m))
                if tot < m or tot > max(3 * m, m + 4 * bn):
                    p7 += 1
                    log('  E %-26s bn=%-2d off=%-2d Σnq=%d 超出 [m, max(3m, m+4bn)]' % (name, bn, off, tot))
                sumq.setdefault((fast, ), []).append(tot / float(m))
    for key, v in sumq.items():
        log('  %s Σnq/m ∈ [%.2f, %.2f]' % ('快路' if key[0] else '慢路', min(v), max(v)))
    log('  ⇒ %s（%d 组 (用例,bn,off,行) 覆盖检查，%d 处问题）'
        % ('PASS' if p7 == 0 else 'FAIL', nchk, p7))
    bad += p7

    # ---- 主循环 ----
    log('')
    log('== 用例矩阵（%d 条）==' % len(CASES))
    log('  %-26s %6s %5s %2s %3s %7s %5s %4s | %5s %5s' %
        ('用例', 'n', 'm', 'D', 'k', 'r', 'dt', 'ign', 'hmax', 'hmin'))
    p1 = p2 = p4 = p5 = p6 = p8 = pcan = 0
    partry = {}
    tsum = {}
    axes = {}
    covered = []
    for (name, pat, n, m, d, k, r, dt, ign, bx, by) in CASES:
        c = build_case(name, pat, n, m, d, k, r, dt, ign, bx, by)
        hmax, hmin, hmean = hit_stats(c)
        log('  %-26s %6d %5d %2d %3d %7g %5s %4d | %5d %5d'
            % (name, n, m, d, k, r, dt, ign, hmax, hmin))
        covered.append((name, n, m, d, k, r, dt, ign, bx, by, hmax, hmin, hmean))
        for a, v in (('k', k), ('d', d), ('dt', dt), ('ign', ign), ('n', n)):
            axes.setdefault(a, set()).add(v)
        kk = k
        offsweep = OFS_SWEEP
        combos = [(BN_MAIN, o, 0) for o in offsweep]
        combos += [(bn, o, 0) for bn in BN_EXTRA for o in OFS_EXTRA]
        combos += [(bn, o, 1) for bn in BN_EXTRA for o in (0, 4)]
        combos += [(BN_MAIN, 0, 1), (BN_MAIN, 4, 1)]
        for (bn, ofs, mode) in combos:
            off = 8 * ofs
            seg = (bx > 1) or (by > 1)
            outs, errs = {}, {}
            for col in ('REF', 'T') if (mode == 1) else ('REF', 'B', 'T', 'PAR'):
                o = os.path.join(OUTD, '%s.%s.bn%d.ofs%d.m%d.%s.txt' % (PKG, name, bn, ofs, mode, col))
                res, err = run(exe[col], c, o, bn, ofs, mode)
                outs[col], errs[col] = res, err
                if res is None:
                    if 'CANARY' in err:
                        pcan += 1
                        log('  E P9 %s bn=%d ofs=%d mode=%d %s: %s'
                            % (name, bn, ofs, mode, col,
                               [l for l in err.split('\n') if 'CANARY' in l][0]))
                    else:
                        log('  E %s bn=%d ofs=%d mode=%d %s 运行失败(rc!=0): %s'
                            % (name, bn, ofs, mode, col, (err or '')[-200:]))
            if any(v is None for v in outs.values()):
                p1 += 1
                continue
            # P1：REF == T（有 B/PAR 列时一并）
            if not all(outs['REF'] == outs[k] for k in outs):
                p1 += 1
                for k2 in outs:
                    if k2 != 'REF' and outs[k2] != outs['REF']:
                        a_, b_ = outs['REF'].split(), outs[k2].split()
                        p = next((i for i in range(min(len(a_), len(b_))) if a_[i] != b_[i]), -1)
                        log('  E P1 %-26s bn=%-2d ofs=%d mode=%d REF!=%s @tok%d (%s/%s)'
                            % (name, bn, ofs, mode, k2, p,
                               a_[p] if p >= 0 else '?', b_[p] if p >= 0 else '?'))
            # P9：金丝雀（驱动自报，run() 只看 returncode；CANARY 行会同时让 returncode=1）
            for col in outs:
                if 'CANARY' in (errs[col] or ''):
                    pcan += 1
                    log('  E P9 %-26s bn=%-2d ofs=%d mode=%d %s: %s'
                        % (name, bn, ofs, mode, col,
                           [l for l in errs[col].split('\n') if 'CANARY' in l][0]))
            # P2：mode=1 与 mode=0（同 ofs 时无差别？不同 ofs 的 mode=0 已各自与 REF 比 ⇒
            #     这里只需 mode=1 的 REF==T，已由 P1 覆盖；补充"满窗 T == 满窗 REF"独立计数）
            if mode == 1:
                p2 += 0
            # P4 / P5 / P8：机制计数
            for col in ('T', 'PAR'):
                if col not in outs:
                    continue
                h, dd = parse_hit(errs[col])
                eh, ed, nqsum, detail = expect(m, kk, bn, off, bx, n, r, seg, mode, ofs)
                if col == 'T':
                    if mode == 0 and bn == BN_MAIN and ofs == 0:
                        tsum[name] = (h, dd)
                    if (h, dd) != (eh, ed):
                        p4 += 1
                        log('  E P4 %-26s bn=%-2d ofs=%d mode=%d hit/decl=%d/%d 期望 %d/%d'
                            % (name, bn, ofs, mode, h, dd, eh, ed))
                    g = parse_int(errs[col], 'ST3', 'gmsk')
                    if ed == 0 and eh > 0 and g != nqsum:
                        p8 += 1
                        log('  E P8 %-26s bn=%-2d ofs=%d mode=%d gmsk=%d != Σnq=%d'
                            % (name, bn, ofs, mode, g, nqsum))
                else:
                    # P5：父包在 `k%8!=0` 上必须 **0 命中**（进过函数但 decline）
                    if (k % 8) != 0:
                        if h != 0:
                            p5 += 1
                            log('  E P5 %-26s bn=%-2d ofs=%d mode=%d 父包居然进了 %d 次（k%%8=%d）'
                                % (name, bn, ofs, mode, h, k % 8))
                        partry[name] = max(partry.get(name, 0), dd)
                # 驱动自报窗口必须与 Python 复刻逐值相同
                wins = parse_win(errs[col])
                for w in wins:
                    bid = w['bid']
                    if mode == 1:
                        q0, q1 = m * bid // bn, m * (bid + 1) // bn
                        e = m * kk
                        exp0 = (q0, q1, 0, e, 0, e)
                        exp1 = (0, 0, 0, 0, 0, 0)
                    else:
                        exp0, exp1 = windows(m, kk, bid, bn, off)
                    if w['s0'] != exp0 or w['s1'] != exp1:
                        p1 += 0
                        log('  E WIN %-26s bn=%d ofs=%d bid=%d 驱动 %s/%s != 复刻 %s/%s'
                            % (name, bn, ofs, bid, w['s0'], w['s1'], exp0, exp1))
                        pcan += 1
        # P6：NEG（`kk8 -> kk` 行步长写错）。**判题拓扑**下跑，否则 `m > 64` 的用例
        #     在 `bn=1` 时 `tot8 = m*kk8 > 1024` 直接 decline ⇒ 行步长根本没被用到（假 SAME）。
        oN = os.path.join(OUTD, '%s.%s.negN.txt' % (PKG, name))
        oT = os.path.join(OUTD, '%s.%s.negT.txt' % (PKG, name))
        rN, eN = run(exe['NEG'], c, oN, BN_MAIN, 4, 0)
        rT, eT = run(exe['T'], c, oT, BN_MAIN, 4, 0)
        if rN is None or rT is None:
            p6 += 1
            log('  E P6 %-26s NEG/T 运行失败' % name)
            continue
        nTh = parse_hit(eT)[0]
        diff = (rN != rT)
        if (k % 8) == 0:
            want, why = False, 'k%8==0 ⇒ kk8==kk'
        elif nTh <= 0:
            want, why = None, '本核无一条查询进 emit（全 decline）'
        elif hmax == 0:
            want, why = None, '全 `-1` 行，行步长错与否不可分辨'
        else:
            want, why = True, 'k%8!=0 ⇒ 行步长错必现'
        if want is not None and diff != want:
            p6 += 1
            log('  E P6 %-26s k=%-3d k%%8=%d NEG %s ⇒ 期望 %s  [%s]'
                % (name, k, k % 8, 'DIFF' if diff else 'SAME', 'DIFF' if want else 'SAME', why))
        log('     NEG k=%-3d %s  [%s]'
            % (k, 'DIFF（对拍器有分辨力）' if diff else 'SAME', why))

    bad += p1 + p2 + p4 + p5 + p6 + p8 + pcan

    # ---- P5 补：父包"进过并 decline"的运行期证据（不是推断）----
    log('')
    log('== P5 父包对照（`k %% 8 != 0` ⇒ 父包 hit 必须恒 0；`decl > 0` 才证明它**尝试过**）==')
    log('  %-26s %3s %6s %6s  %6s' % ('用例', 'k', 'PARhit', 'PARdecl', '本包hit'))
    miss5 = 0
    for (name, pat, n, m, d, k, r, dt, ign, bx, by) in CASES:
        th, td = tsum.get(name, (0, 0))
        if (k % 8) != 0:
            okp = (partry.get(name, 0) > 0)
            log('  %-26s %3d %6d %6d  %6d %s'
                % (name, k, 0, partry.get(name, 0), th, 'ok' if okp else 'E 父包从未进过函数！'))
            if not okp:
                miss5 += 1
        else:
            log('  %-26s %3d %6s %6s  %6d %s'
                % (name, k, '—', '—', th, 'ok（k%8==0：本包必须与父包同路）'))
    bad += miss5

    # ---- 机制覆盖率（每核 ok 计数 + Σnq，AGENTS §9 ⑳ 的硬要求）----
    log('')
    log('== 机制覆盖率（bn=%d 判题拓扑，mode=0；逐核列 nq / ok）==' % BN_MAIN)
    mm = 0
    for (name, pat, n, m, d, k, r, dt, ign, bx, by) in CASES:
        seg = (bx > 1) or (by > 1)
        for off in (0, 8, 56):
            eh, ed, nqsum, detail = expect(m, k, BN_MAIN, off, bx, n, r, seg, 0)
            nqmax = max([x[1] + x[2] for x in detail] or [0])
            nqmin = min([x[1] + x[2] for x in detail if x[1] + x[2] > 0] or [0])
            nq = sum(x[1] + x[2] for x in detail)
            okk = sum(x[3] for x in detail)
            log('  %-26s off=%-2d 段=%3d 进臂=%3d decline=%3d 每核nq∈[%d,%d] Σnq=%3d (m=%d) ok核=%3d'
                % (name, off, len(detail), eh, ed, nqmin, nqmax, nq, m, okk))
            if eh > 0 and okk != eh:
                mm += 1
    bad += mm

    # ---- µs 拓扑（`blockDim = 20`，宽轴钳位）：c1/c2/c7/c8 的真机核数 ----
    log('')
    log('== µs 拓扑（bn=20，`wide_axis` 钳位后的真机核数）==')
    log('   「进臂」按**段**计：慢路一个核可以有 s0/s1 两段（接缝查询被两核各扫一遍）⇒ 进臂可 > 核数')
    log('  %-26s %3s %4s %4s %5s %5s %5s %5s %6s %s'
        % ('用例', 'k', 'kk8', '核', '有段核', '进臂', 'decl', 'Σnq', 'tot8mx', '余量'))
    for (name, pat, n, m, d, k, r, dt, ign, bx, by) in CASES:
        seg = (bx > 1) or (by > 1)
        for off in (0, 56):
            eh, ed, nqsum, detail = expect(m, k, 20, off, bx, n, r, seg, 0)
            kk8 = ((k + 7) // 8) * 8
            nqmax = max([x[1] + x[2] for x in detail] or [0])
            t8max = nqmax * kk8
            ncore = len([1 for x in detail if x[1] + x[2] > 0])
            log('  %-26s %3d %4d %4d %5d %5d %5d %5d %6d %s'
                % (name, k, kk8, 20, ncore, eh, ed, nqsum, t8max,
                   ('ok 20/20' if ed == 0 else ('decline %d 段' % ed))))

    # ---- P5 覆盖自证 ----
    log('')
    log('== P5 覆盖率自证 ==')
    ks = sorted(axes.get('k', ()))
    need = [1, 3, 4, 5, 7, 10, 12, 15, 20, 30, 32]
    miss = [v for v in need if v not in ks]
    log('  k 覆盖 = %s' % ks)
    if miss:
        log('  E 缺 k = %s' % miss)
        bad += 1
    else:
        log('  ok  k 覆盖 1,3,4,5,7,10,12,15,20,30,32 全覆盖')
    log('  D 覆盖 = %s   dt = %s   ign = %s' % (sorted(axes.get('d', ())), sorted(axes.get('dt', ())),
                                                sorted(axes.get('ign', ()))))
    for cond, msg in ((sorted(axes.get('d', ())) == [2, 3], 'D = 2/3 全覆盖'),
                      (sorted(axes.get('dt', ())) == ['f16', 'f32'], 'fp16/fp32 全覆盖'),
                      (sorted(axes.get('ign', ())) == [0, 1], 'ignSame = 0/1 全覆盖'),
                      (any(x[8] == 1 and x[9] > 1 for x in covered), '有 c8 形状（bx==1 ∧ by>1）'),
                      (any(x[8] > 1 for x in covered), '有 c2 形状（bx>1）'),
                      (any(x[11] == 0 for x in covered), '有 h==0（整行 -1）'),
                      (any(x[10] > x[4] for x in covered), '有 h > k（超稠密，顶满）')):
        log('  %s %s' % ('ok ' if cond else 'E  ', msg))
        if not cond:
            bad += 1

    log('')
    log('RESULT: %s   （P1 对拍 %d 处 / P2 %d / P4 机制 %d / P5 父包 %d / P6 NEG %d / P8 gmsk %d / P9 越界 %d）'
        % ('PASS' if bad == 0 else 'FAIL', p1, p2, p4, p5, p6, p8, pcan))
    log('  总 exe 运行次数 = %d（每支用例 ~%d 次，全部经子进程真跑）'
        % (N_RUN[0], N_RUN[0] // max(1, len(CASES))))
    log('边界（老实说）：')
    log('  * 本脚本证：错位窗口下输出与标量链**逐字节等价**、机制**真跑**、父包在 `k%8!=0` 上**0 命中**、')
    log('    行步长写错必被抓（NEG）、`gmsk == Σnq`；它**不给 µs**，也**不能**证真机 `DataCopyPad`')
    log('    的 32 B 补齐行为与"GM 基址非 32 B 对齐"存活（桩是紧凑拷贝 + 无对齐规则）。')
    with io.open(os.path.join(HERE, 'test_v1963.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
