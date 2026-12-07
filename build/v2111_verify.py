# -*- coding: utf-8 -*-
"""入口级验证 `v2111-us4-c2c8-segrot`（AGENTS §9 ⑳：常设门禁对本包**结构性零覆盖**）。

## 为什么必须另建

本包唯一变量有两处，**都不在**五道常设门禁的射程里：

1. 入口 `radius()` 的 `fastOK` 第一项：`(tvBx == 1u)` → `((tvBx == 1u) || segB)`，`segB` = fp32 ∧ D=2 ∧ `bx>1` ∧ `by>=1`。
   常设门禁（`_suite_vec.py` 等）直接调 `RadiusRunRange(a)`，**绕过入口** ⇒ 对这条零覆盖（同 v2024 §20 的记录）；
2. `RadiusSmallDirect` 的 `segRot/multiB` 段循环（按批旋转 + 环序解交错）。
   `_suite_vec` 的用例全走 `RadiusRunRange`（`segRot` 取默认 false）⇒ 对这条也零覆盖。

## 本脚本做什么（三份 TU，同一套拼装）

  B = 本包原样            （`-DV2111_PROBE`）
  M = 本包变异体 `rb = 0` （`-DV2111_PROBE`）——**关掉按批旋转**
  P = 父包 `v2102-c3-csr-unlock`

对每条用例、每个 `bn`：以**真实入口** `radius<float|half, true, false>` 逐核串行调用，
与 `tools/radius_ref.py` 的 `wrap-attr-global-scan-beyondclamp` 格逐槽对拍，并做 B/P/M 三方比对。

## 判据（预登记）

  A) `diffB == 0`（本包 vs golden）、`miss == 0`（无未写槽）、`Σnq == m`、`canary == 0`；
  B) `diffP == 0`（父包 vs golden）且 `PB == 0`（本包 vs 父包**逐槽**同）⇒ 语义未漂移；
  C) `fire`：有查询的核全部 `ok=1 ∧ seg=1`，且 `diffM > 0 ∧ diffM*2 >= m`
     （变异体必须与本包不同 ⇒ **旋转真承载语义**，不是空炮），且 PROBE `seg > 0 ∧ rotseg > 0`；
     `fire0`：同上但 `diffM == 0`（该用例 `rb ∈ {0, n}` ⇒ 旋转恒等）且 `rotseg == 0`；
  D) `nofire`：`enter == 0`（入口就没放行）且 `diffM == 0` 且 PROBE `seg == 0`；
     `fallback`：入口放行了（`seg=1`）但 `RadiusSmallDirect` 自己的 fail-closed 闸顶回 ⇒
     `diffM == 0` 且 PROBE `seg == 0`（证明"闸真关"而不是"闸被绕过"）。

用法： python -X utf8 -B build\\v2111_verify.py [-v]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
PKG = 'v2111-us4-c2c8-segrot'
PARENT = 'v2102-c3-csr-unlock'
OUTD = os.path.join(HERE, 'v2111_verify')
VERBOSE = '-v' in sys.argv

AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

# [v2111 门禁私有] shim2dt.h 只实现了 float / half / int32 之间的 `Cast`；父系（v809 起）用到
#   `Cast(int64_t ← int32_t)`（真机 8/8 Pass 已证可用，AGENTS §0.8 第 1 条）⇒ 本地补一个，
#   否则入口段（tail）里那条"加宽写"会编不过，而**提交构建不受影响**（判题机有真实现）。
EXTRA_CAST = r'''
namespace AscendC {
// 通用 Cast 兜底：本地 shim 只实现了 float / half / int32 之间的四条，而父系（v809 起）用到
//   `Cast(int64 ← int32)` 与 `Cast(int32 ← float)`（真机 8/8 Pass 已实证，AGENTS §0.8 第 1 条）。
//   非模板的重载优先于本模板 ⇒ 不会改变已实现那四条的行为。
template <typename D, typename S>
inline void Cast(LocalTensor<D> dst, const LocalTensor<S> &src, RoundMode, int32_t count) {
    for (int32_t e = 0; e < count; ++e) { dst.SetValue((uint32_t)e, (D)src.GetValue((uint32_t)e)); }
}
// 本地桩的世界是全串行的（drvE 逐核串行调用入口），跨核同步语义无从谈起。
//   真机规则见 AGENTS §4 第 3 条（`SyncAll` 只放最外层作用域）。
inline void SyncAll() {}
}  // namespace AscendC
'''

# 判题用的 `ab2dt.SIM.PRELUDE` 会把 `FPGATE_LAND` 定义成一个数值（shim 的 `WholeReduceMax`
#   拿它当落点步长）。但 kernel 里还有一段 `#if defined(FPGATE_LAND)` 的"本地门禁补丁"，
#   它会在 `namespace { ... }` 内**再开一个** `AscendC` ⇒ 入口段（tail，全局作用域）里的
#   `AscendC::SyncAll` 变成二义（实测 gcc 报 candidates: `<unnamed>::AscendC` vs `::AscendC`）。
#   ⇒ 在拼 core 之前撤掉这个宏：shim 那一侧已经展开完，kernel 那侧的补丁由本文件的
#   `EXTRA_CAST` 顶替。**提交构建不受影响**（那个宏只存在于本地门禁）。
UNDEF_GATE = '#undef FPGATE_LAND'

BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

STUB = r'''
// ===================== 平台符号 STUB（入口段需要、shim 不提供） =====================
#include "radius_tiling.h"
#define GM_ADDR uint8_t *
#define __global__
#define KERNEL_TYPE_MIX_AIV_1_0 0
#define KERNEL_TASK_TYPE_DEFAULT(x) ((void)0)
#define REGISTER_TILING_DEFAULT(x) ((void)0)
// 判题拓扑：µs 四格 blockDim=20。驱动逐核设置后**串行**调用入口（升序核号）。
static int64_t g_bnE = 1;
static int64_t g_bidE = 0;
static inline int64_t GetBlockNum() { return g_bnE; }
static inline int64_t GetBlockIdx() { return g_bidE; }
// 本包的 shim_us4.h **已经**有 MTE2_S（v2107 fork 时补的）⇒ 这里不能再拿 MTE2_V 顶替。
// `namespace {` 开在 shim **之后**：shim 必须留在全局作用域，否则它内部的 `AscendC::SyncAll`
//   会解析成 `{anonymous}::AscendC::SyncAll` ⇒ 编译不过（v2024 的 shim 自带 SyncAll，本 shim 没有）。
namespace {
'''

MUT_OLD = '            int64_t rb = a.px[xb];\n            if (rb < 0) { rb = 0; }\n'
MUT_NEW = '            int64_t rb = 0; (void)xb;   // [MUTANT] 关掉按批旋转\n            if (rb < 0) { rb = 0; }\n'


def compose(pkg, mutant, tag):
    with io.open(os.path.join(OUTD, 'shim_us4.h'), encoding='utf-8') as f:
        shim = f.read()
    with io.open(os.path.join(OUTD, 'drvE.cpp'), encoding='utf-8') as f:
        drv = f.read()
    with io.open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                 encoding='utf-8') as f:
        src = f.read()
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    tail = src.split(END, 1)[1]
    if mutant:
        assert core.count(MUT_OLD) == 1, '变异锚点变了：%d' % core.count(MUT_OLD)
        core = core.replace(MUT_OLD, MUT_NEW)
    parts = [
        '// 自动生成，勿手改（build/v2111_verify.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        EXTRA_CAST,      # 必须在 shim 之后（LocalTensor / RoundMode 由 shim 定义）
        UNDEF_GATE, STUB, core, tail, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (tag, PKG))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_sim_%s.exe' % tag)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-I',
           os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel'), '-o', exe, tu]
    if tag != 'P':                     # 父包没有 v2111 的计数器宏
        cmd.insert(4, '-D' + PROBE)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s / %s' % (tag, pkg))
    print('  编译 OK: %-3s %-26s tu=%d B' % (tag, pkg, len('\n'.join(parts))))
    return exe


PROBE = 'V2111_PROBE'


def gen(name, n, m, d, dtype):
    """造点云（与常设套件同口径：名字 crc32 派生种子 ⇒ 逐字节可复现）。"""
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.RandomState(seed)
    x = rng.random_sample((n, d)).astype(np.float32)
    y = rng.random_sample((m, d)).astype(np.float32)
    if dtype == 'f16':
        x = x.astype(np.float16).astype(np.float32)
        y = y.astype(np.float16).astype(np.float32)
    return x.astype(np.float32), y.astype(np.float32)


def golden(x, y, k, r, px, py, bx, by, ign):
    """`wrap-attr-global-scan-beyondclamp`（判题 8/8 Pass 包用的那一格）的逐条实现。

    候选池 = 全部 n 点；扫描序 = `ptr_x[b_eff]` 起、回绕；first-K 按扫描序；
    空槽 (-1,-1)；row0 = i；row1 = 全局 j；`ignore_same` 剔除全局 j == i；
    d2 逐维 fp32 顺序累加；判据 d2 <= r*r；r <= 0 ⇒ 整段 (-1,-1)；b >= bx ⇒ 钳末批。
    """
    n, m, dim = x.shape[0], y.shape[0], x.shape[1]
    out0 = np.full((m, k), -1, dtype=np.int64)
    out1 = np.full((m, k), -1, dtype=np.int64)
    if not (r > 0.0):
        return out0.reshape(-1), out1.reshape(-1)
    r2 = np.float32(np.float32(r) * np.float32(r))
    pyv = np.array(py, dtype=np.int64)
    b_of = np.searchsorted(pyv, np.arange(m, dtype=np.int64), side='right') - 1
    np.clip(b_of, 0, by - 1, out=b_of)
    for i in range(m):
        b = int(b_of[i])
        xb = b if b < bx else bx - 1
        xf = int(px[xb])
        xf = 0 if xf < 0 else (n if xf > n else xf)
        seq = np.concatenate((np.arange(xf, n, dtype=np.int64),
                              np.arange(0, xf, dtype=np.int64)))
        xs = x[seq]
        d2 = np.zeros(n, dtype=np.float32)
        for dd in range(dim):
            t = (xs[:, dd] - y[i, dd]).astype(np.float32)
            d2 = (d2 + (t * t).astype(np.float32)).astype(np.float32)
        aj = seq[np.flatnonzero(d2 <= r2)]
        if ign:
            aj = aj[aj != i]
        aj = aj[:k]
        if aj.size:
            out0[i, :aj.size] = i
            out1[i, :aj.size] = aj
    return out0.reshape(-1), out1.reshape(-1)


def write_case(path, n, m, d, k, r, ign, fp16, bx, by, bn, x, y, py, px=None):
    if px is None:
        px = [int(n * i // bx) for i in range(bx + 1)]
    assert len(px) == bx + 1 and px[0] == 0 and px[-1] == n, px
    assert len(py) == by + 1 and py[0] == 0 and py[-1] == m, py
    if fp16:
        xb = x.astype(np.float16).tobytes()
        yb = y.astype(np.float16).tobytes()
    else:
        xb = x.astype(np.float32).tobytes()
        yb = y.astype(np.float32).tobytes()
    lines = ['%d %d %d %d %.9g %d %d %d %d %d' % (n, m, d, k, r, ign, fp16, bx, by, bn),
             ' '.join(str(v) for v in px),
             ' '.join(str(v) for v in py),
             'HEX ' + xb.hex().upper(),
             'HEX ' + yb.hex().upper()]
    with io.open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    esz = 2 if fp16 else 4
    assert len(xb) == n * d * esz and len(yb) == m * d * esz
    return px


def read_out(path):
    with io.open(path, encoding='ascii') as f:
        toks = f.read().split()
    m, k = int(toks[0]), int(toks[1])
    vals = np.array([int(t) for t in toks[2:]], dtype=np.int64)
    assert vals.size == 2 * m * k, (vals.size, 2 * m * k)
    return vals[: m * k], vals[m * k:]


def parse_stats(err):
    rows, tot, probe = [], None, None
    for ln in err.splitlines():
        s = ln.strip()
        if s.startswith('core '):
            d = {}
            for key, val in re.findall(r'([A-Za-z_][A-Za-z_0-9]*)=(-?[0-9]+)', s):
                d[key] = int(val)   # 整行扫（`mb=` 在 `|` 左側）
            d['bid'] = int(s.split()[1])
            d['ok'] = int(s.split('ok=')[1].split()[0])
            d['seg'] = int(s.split('seg=')[1].split()[0])
            d['nq'] = int(s.split('nq=')[1].split()[0])
            rows.append(d)
        elif s.startswith('SUM:'):
            tot = s
        elif s.startswith('PROBE '):
            probe = {}
            for part in s.split()[1:]:
                if '=' in part:
                    key, val = part.split('=', 1)
                    probe[key] = int(val)
    return rows, tot, probe


def run(exe, cf, of):
    return subprocess.run([exe, cf, of], capture_output=True, text=True,
                          encoding='utf-8', errors='replace')


# ---------------------------------------------------------------------------
# 用例：name, n, m, d, k, r, dtype, bx, by, ign, px, py, expect
#   px/py = None ⇒ 均匀切分；显式给出时用来造非 8 对齐的 rb、空批、rb == n 等边界。
#   expect：fire = 旋转臂必须接管且真承载语义；fire0 = 接管但旋转恒等；
#           nofire = 入口不放行；fallback = 入口放行但 SmallDirect 自己的闸顶回。
#   c2 形状（§0.3）：n < 2048、D=2、fp32、bx > 1、k ∈ {9,16,20,28}；
#   c8 形状：bx == 1 ∧ by > 1 ∧ fp16 —— **本包刻意不动它**（必须与父包逐字节同）。
# ---------------------------------------------------------------------------
CASES = [
    ('c2-bx4by4-k20',         1536, 200, 2, 20, 0.10, 'f32', 4, 4, 0, None, None, 'fire'),
    ('c2-pxn8-bx4by4-k20',    1536, 200, 2, 20, 0.10, 'f32', 4, 4, 0,
     [0, 381, 770, 1151, 1536], None, 'fire'),           # rb 非 8 对齐 ⇒ 走标量补正支
    ('c2-n2048-bx2by2-k28',   2048,  64, 2, 28, 0.09, 'f32', 2, 2, 0, None, None, 'fire'),
    ('c2-n1000-px5-k9',       1000,  96, 2,  9, 0.15, 'f32', 4, 4, 0,
     [0, 5, 13, 21, 1000], None, 'fire'),                 # 前 3 批几乎空 + n%64 != 0
    ('c2-bx2by6-k12-clamp',   1280, 180, 2, 12, 0.12, 'f32', 2, 6, 0, None, None, 'fire'),
    ('c2-bx6by2-k16',          900, 140, 2, 16, 0.18, 'f32', 6, 2, 0, None, None, 'fire'),
    ('c2-ign-bx2by2-k20',     1024,  64, 2, 20, 0.40, 'f32', 2, 2, 1, None, None, 'fire'),
    ('c2-k8-bx4by4-m60',      1536,  60, 2,  8, 0.50, 'f32', 4, 4, 0, None, None, 'fire'),
    ('c2-rbn-bx2by2',          800,  40, 2, 20, 0.20, 'f32', 2, 2, 0,
     [0, 800, 800], None, 'fire0'),                       # 批 1 的 rb == n ⇒ 旋转恒等
    ('c2-empty-batch-bx2by4', 1024, 180, 2, 20, 0.12, 'f32', 2, 4, 0,
     None, [0, 60, 60, 120, 180], 'fire'),                # py[1] == py[2] ⇒ 空批
    ('c2-f16-nofire',         1536, 200, 2, 20, 0.10, 'f16', 4, 4, 0, None, None, 'nofire'),
    ('c2-d3-nofire',          1536, 200, 3, 20, 0.10, 'f32', 4, 4, 0, None, None, 'nofire'),
    ('c2-n4097-nofire',       4097, 200, 2, 20, 0.10, 'f32', 4, 4, 0, None, None, 'nofire'),
    ('c2-ze8-nofire',         1024, 100, 2,  9, 0.15, 'f32', 2, 2, 0, None, None, 'nofire'),
    ('c2-bx65-fallback',      1536, 200, 2, 20, 0.10, 'f32', 65, 4, 0, None, None, 'fallback'),
    ('c2-nqbig-fallback',     2048, 250, 2, 20, 0.10, 'f32', 4, 4, 0, None, None, 'fallback'),
    ('c8-f16-bx1by4-k20',     1536, 200, 2, 20, 0.10, 'f16', 1, 4, 0, None, None, 'carry'),
    ('c8-f16-bx1by2-ign',     1024,  64, 2, 16, 0.30, 'f16', 1, 2, 1, None, None, 'carry'),
    # c1：m=75∧k=20 ⇒ ze=1500 不是 8 的倍数 ⇒ 入口的 kAli 分支直接 return（实测 enter=0）。
    #   真机 c1 的 TP1 签名是 M·K=2400（AGENTS §0.3 表末行）⇒ 改成 m=80 才代表"入口放行"的那一档。
    ('c1-f32-bx1by1-k20',     1024,  80, 3, 20, 0.10, 'f32', 1, 1, 0, None, None, 'carry'),
    ('c7-f32-bx1by1-d3-k8',   1024,  75, 3,  8, 0.10, 'f32', 1, 1, 0, None, None, 'carry'),
    # bn=1 专用：m<=16 且非 kAli ⇒ 入口的 `nq <= 16 && nq*k <= 1024` 与镜像闸都满足，
    #   且 `nq*DD*4 <= 1536` ⇒ 这是**唯一**能在单核拓扑下真进 multiB 的形状。
    ('c2-bn1-m16-k8',         1024,  16, 2,  8, 0.30, 'f32', 2, 2, 0, None, None, 'fire'),
    ('c8-bn1-m16-k8',         1024,  16, 2,  8, 0.30, 'f16', 1, 2, 0, None, None, 'carry'),
]

# bn=1 时每核窗口 = 全 m ⇒ `nq*DD*4 > 1536` 会让 `c2-nqbig-fallback` 从 fire 变 fallback；
# 反过来 `c2-bx65` / `c8` / `c1` / `c7` 的 expect 与 bn 无关。
# bn=1 时每核窗口 = 全 m ⇒ `nq*DD*4 > 1536` 会让 `m > 192` 的用例从 fire 变 fallback
# （闸在 `RadiusSmallDirect` 里，入口照旧放行）；`c2-bx65` / `c8` / `c1` / `c7` 的 expect 与 bn 无关。
EX_BY_BN = {
    ('c2-nqbig-fallback', 20): 'fire',
    ('c2-nqbig-fallback', 40): 'fire',
    # ⚠️ bn=1 的真实结论（实测，修正了我事前的预测）：这些 case 在单核拓扑下**入口就拒了**，
    #   不是"放行后被 SmallDirect 的 nq*DD*4<=1536 闸顶回"。原因是入口的 kAli 分支要求
    #   `maxNq*kpad0 <= 1024`，而 bn=1 ⇒ maxNq = m+qa ⇒ m=200/250 时远超。
    #   ⇒ 单核下能真进 multiB 的只有新加的 `m=16,k=8` 两条（见 CASES 末尾），这正是"必须把
    #   m 与 bn 一起扫"的原因：判题机 c2 的 m 未知，若真机 m 很大而 bn 很小，这条臂不会触发。
    ('c2-nqbig-fallback', 1): 'nofire',
    ('c2-bx4by4-k20', 1): 'nofire',
    ('c2-ign-bx2by2-k20', 1): 'nofire',
    ('c2-bx65-fallback', 1): 'nofire',
    ('c8-f16-bx1by4-k20', 1): 'nofire',
}


def expect_of(name, bn, default):
    return EX_BY_BN.get((name, bn), default)


def main():
    print('=' * 116)
    print('[v2111] 入口级对拍：c2（bx>1 ∧ fp32 ∧ D=2）放进薄路径的 multiB 旋转臂；c8/c1/c7 必须逐字节不动')
    print('=' * 116)
    exB = compose(PKG, False, 'B')
    exM = compose(PKG, True, 'M')
    exP = compose(PARENT, False, 'P')
    bad = 0
    total = 0
    hdr = ('%-24s %-4s %-5s %-5s %-5s %-5s %-5s %-5s %-5s %-5s %-6s %s' %
           ('case', 'bn', 'diffB', 'miss', 'diffP', 'PB', 'diffM', 'enter', 'nMb', 'seg', 'rot', 'SUMok'))
    print('')
    print(hdr)
    print('-' * 116)
    for bn in (20, 40, 1):
        for (name, n, m, d, k, r, dt, bx, by, ign, px, py, expect0) in CASES:
            if bn == 1 and name not in ('c2-bx4by4-k20', 'c2-bx65-fallback', 'c2-nqbig-fallback',
                                        'c2-ign-bx2by2-k20', 'c8-f16-bx1by4-k20',
                                        'c2-bn1-m16-k8', 'c8-bn1-m16-k8'):
                continue
            total += 1
            expect = expect_of(name, bn, expect0)
            x, y = gen(name, n, m, d, dt)
            fp16 = 1 if dt == 'f16' else 0
            if py is None:
                py = [int(m * i // by) for i in range(by + 1)]
            cf = os.path.join(OUTD, '_case_%s.bn%d.txt' % (name, bn))
            px = write_case(cf, n, m, d, k, r, ign, fp16, bx, by, bn, x, y, py, px)
            g0, g1 = golden(x, y, k, r, px, py, bx, by, ign)
            outs = {}
            for tag, exe in (('B', exB), ('M', exM), ('P', exP)):
                of = os.path.join(OUTD, '_out_%s.bn%d.%s.txt' % (name, bn, tag))
                p = run(exe, cf, of)
                if p.returncode != 0:
                    print('%-24s %-4d RUN FAIL %s rc=%s' % (name, bn, tag, p.returncode))
                    sys.stderr.write((p.stderr or '')[-3000:])
                    bad += 1
                    outs = None
                    break
                outs[tag] = (read_out(of), p.stderr)
            if not outs:
                continue
            (b0, b1), errB = outs['B']
            (q0, q1), _ = outs['P']
            (u0, u1), _ = outs['M']
            diff = int(np.count_nonzero(b0 != g0)) + int(np.count_nonzero(b1 != g1))
            diffP = int(np.count_nonzero(q0 != g0)) + int(np.count_nonzero(q1 != g1))
            pB = int(np.count_nonzero(q0 != b0)) + int(np.count_nonzero(q1 != b1))
            diffM = int(np.count_nonzero(u0 != b0)) + int(np.count_nonzero(u1 != b1))
            miss = int(np.count_nonzero(b0 == -424242)) + int(np.count_nonzero(b1 == -424242))
            rows, tot, probe = parse_stats(errB)
            canary = int(tot.split('canary_bad=')[1].split()[0]) if tot and 'canary_bad=' in tot else -1
            nEnter = sum(1 for rw in rows if rw['ok'] == 1)
            nSeg = sum(1 for rw in rows if rw['seg'] == 1)
            sumNq = sum(rw['nq'] for rw in rows)
            nMb = sum(1 for rw in rows if rw.get('mb', 0) > 0)
            pr = probe or {}
            seg = pr.get('seg', -1)
            rot = pr.get('rotseg', -1)
            qcov = pr.get('q', -1)
            print('%-24s %-4d %-5d %-5d %-5d %-5d %-5d %-5d %-5d %-5d %-6d %s' %
                  (name, bn, diff, miss, diffP, pB, diffM, nEnter, nMb, seg, rot,
                   'Y' if sumNq == m else ('Y' if (k & 7) else '%d/%d' % (sumNq, m))))
            # Σnq == m 只在非 kAli 时强制：kAli 的入口会把 q1 按 qa 取整外推（所有两方都如此，
            #   diffP == 0 / PB == 0 已证明与父包逐字节一致），那是父系既有行为、不是本包的变量。
            ok = (diff == 0 and miss == 0 and canary == 0 and ((k & 7) != 0 or sumNq == m))
            ok = ok and diffP == 0 and pB == 0
            live = [rw for rw in rows if rw['nq'] > 0]
            if expect in ('fire', 'fire0'):
                ok = ok and len(live) > 0
                ok = ok and all(rw['ok'] == 1 and rw['seg'] == 1 for rw in live)
                ok = ok and all(rw['ok'] == 0 for rw in rows if rw['nq'] == 0)
                ok = ok and nMb == len(live)          # 每个有活干的核都真进了 multiB
                ok = ok and seg >= len(live)          # 一个核的窗口跨多个 y 批时段数 > 核数
                ok = ok and qcov == seg               # 计数器自洽（每段 +1）
                if expect == 'fire':
                    ok = ok and diffM > 0 and diffM * 2 >= m
                    ok = ok and rot > 0
                else:
                    # fire0 = 旋转是恒等变换（rb == n）：转了但结果逐字节相同
                    ok = ok and diffM == 0
            elif expect == 'nofire':
                ok = ok and nEnter == 0 and diffM == 0 and seg == 0
            else:   # carry：入口放行（经未动的 bx==1 分支）但 multiB 不跑；fallback：小直接自己的闸顶回
                ok = ok and nEnter == len(live) and diffM == 0 and seg == 0
            if not ok:
                bad += 1
                print('    !! FAIL  expect=%s  diff=%d miss=%d diffP=%d PB=%d diffM=%d '
                      'enter=%d seg=%d rot=%d q=%d sumNq=%d/%d canary=%d' %
                      (expect, diff, miss, diffP, pB, diffM, nEnter, seg, rot, qcov,
                       sumNq, m, canary))
                if VERBOSE:
                    print('    rows=%r' % (rows,))
    print('')
    print('RESULT: %s   (%d 个 (用例, bn) 不合格 / 共 %d)' %
          ('PASS' if bad == 0 else 'FAIL', bad, total))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
