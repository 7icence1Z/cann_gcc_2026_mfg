# -*- coding: utf-8 -*-
"""入口级测试 v1995-us4-c2c8（多批 `bx > 1` 的 µs 小格 c2 快路）。

为什么必须另建本脚本（AGENTS.md §9 第 20 条 / §4(d-2)）：
  * 本包唯一变量在**入口 `fastOK`**（`tvBx == 1` → `singleB || segB`）与新增的
    `RadiusSmallDirectSeg`，`build/research/2dtile/drv.cpp` 直接调 `RadiusRunRange`
    ⇒ 绕过入口 ⇒ 五道常设门禁对它**零覆盖**；
  * 五道门禁全跑 `bn=1`，而本改动的端点 `qa` 对齐 / 跨核一致容量闸 / 批号游标都依赖
    "每核一条连续窗口 + 多核并行"，`bn=1` 时退化看不见。

本脚本做什么：
  1. 把 `op_kernel/radius.cpp` 的 [CORE-BEGIN]..[CORE-END] **加** [CORE-END] 之后的入口段
     （`KernelRadius` + `radius<DT_X, SMALL_US>`）拼成一个 TU；平台符号用 STUB 段补齐。
     同一套拼接**同时**用于三个 TU：
       B = 本包原样；M = 本包变异体（`rb` 恒 0 ⇒ **关掉旋转**）；P = 父包 `v1990-us4-c8`。
  2. 以判题拓扑 `bn=20` 逐核**串行**调用真实入口 `radius<half|float, true>`；
  3. 与**独立写的朴素 golden** 逐槽对拍。golden 按 `tools/radius_ref.py` 的
     `wrap-attr-global-scan` 单元实现：候选池 = **全部 n 点**，扫描序从 `ptr_x[b_eff]`
     起并**回绕**，first-K 按扫描序、未命中槽 `(-1,-1)`、`row0 = i`、`row1 = 全局 j`、
     `ignore_same` 时剔除全局 `j == i`、`d2` 逐维 fp32 累加、判据 `d2 <= r*r`。
  4. 报每核 `ok=0/1 / seg / nq`、`Σnq == m`、`canary_bad`、shim 计数器增量。

判据（预登记）：
  A) 8 个用例 `diffB=0`、`miss=0`（B 列 vs golden）；
  B) `Σnq == m`、`canary_bad == 0`；
  C) `diffP=0`（**父包** = 判题机上 8/8 Pass 的那条基线臂，与本包逐字节同结果）；
     `PB=0`（父包 vs 本包逐槽同）—— 这条比 C 更强，直接封死"语义漂移"；
  D) 5 个多批用例：**全部 20 核** `ok=1 ∧ seg` 按用例（c2 用例 `seg=1`、c8 用例 `seg=0`
     走父函数）、`gmsk>0`；`m=500/k=40` 对照：**全部 20 核** `ok=0`（跨核一致铁律）；
  E) 变异体 M：**只用 `bx>1` 的 4 个用例必须与 B 不同**（证明旋转承载语义 ⇒ 非空炮）、
     `bx==1` 的用例**必须与 B 逐字节相同**（证明单批路未被改动）。

用法： python -B build\\v1995_c2\\test_v1995.py [-v]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v1995-us4-c2c8'
PARENT = 'v1990-us4-c8'
OUTD = HERE
VERBOSE = '-v' in sys.argv

AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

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
// shim2dt.h 的 HardEvent 枚举没有 MTE2_S（入口那段 48 B tiling DMA 才用到它；本地替身语义
//   都是"排干"）⇒ 用等效事件 MTE2_V 顶替，只影响本地计数器口径，不影响语义。
#define MTE2_S MTE2_V
// 原文件的 `namespace {` 在 [CORE-BEGIN] **之外** ⇒ 拼 TU 时必须自己开；
//   闭合处正是入口段开头的 `}  // namespace`。
namespace {
'''

# 变异锚点：把旋转起点钉成 0（= 完全关掉本包新增的多批旋转）。
MUT_OLD = '            int64_t rb = a.px[xb];\n'
MUT_NEW = '            int64_t rb = 0; (void)xb;   // [MUTANT] 关掉旋转\n'


def compose(pkg, mutant, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(os.path.join(HERE, 'drvE.cpp'), encoding='utf-8') as f:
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
        '// 自动生成，勿手改（build/v1995_c2/test_v1995.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        STUB, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, tail, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (tag, pkg))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_sim_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w',
                        '-I', os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel'),
                        '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s / %s' % (tag, pkg))
    print('  编译 OK: %-16s %-18s (tu %d B)' % (tag, pkg, len('\n'.join(parts))))
    return exe


# ---------------------------------------------------------------------------
# 用例：name, n, m, d, k, r, dtype, bx, by, ign, kind
#   c2 = D2/f32/bx>1（本包唯一新增那一支）；c8 = bx==1 ∧ by>1（父函数，必须逐字节不变）；
#   c1 = 单批 d3/m=75/k=32（父函数）；bygt = by>bx（钳末批，与基线 L2960 同式）；
#   fb = 对照（m=500/k=40 ⇒ `maxNq*kpad0 > 1024` ⇒ 全体回落 Process）。
# ---------------------------------------------------------------------------
CASES = [
    ('c2-bx4-d2-f32-m160-k10',  777, 160, 2, 10, 0.10, 'f32', 4, 4, 0, 'c2'),
    ('c2-bx8-d2-f32-m200-k7',  1025, 200, 2,  7, 0.09, 'f32', 8, 8, 0, 'c2'),
    ('c2-bx4-d2-f32-m128-k16',  512, 128, 2, 16, 0.18, 'f32', 4, 4, 0, 'c2'),
    # 第 4 例：`by > bx`（钳末批，与基线 L2960 同式）。`m*k = 2024` 必须是 8 的倍数
    #   （入口 `(ze & 7) == 0` 是 `o1` 行首 64 B 对齐闸，`m=180/k=11` 会整核拒 ⇒ 取 184）。
    ('c2-bx2-by6-d2-f32-m184-k11', 640, 184, 2, 11, 0.12, 'f32', 2, 6, 0, 'bygt'),
    ('c8-by4-d2-f32-m160-k9-ign', 1024, 160, 2,  9, 0.15, 'f32', 1, 4, 1, 'c8'),
    ('c8-by4-d2-f16-m120-k10',  900, 120, 2, 10, 0.14, 'f16', 1, 4, 0, 'c8'),
    ('c1-d3-f32-m75-k32',      1024,  75, 3, 32, 0.50, 'f32', 1, 1, 0, 'c1'),
    ('fb-m500-k40',            1000, 500, 2, 40, 0.10, 'f16', 1, 1, 0, 'fb'),
]
BN = 20
# 第 2 个用例让 y 的第 1 批**空**（py[1] == py[2]）：空批不拥有任何查询 ⇒ 覆盖
#   "批号游标跳过空批" 与 golden 的 `searchsorted(..., 'right') - 1` 同判。
EMPTY_BY = {'c2-bx8-d2-f32-m200-k7': [0, 25, 25, 50, 75, 100, 150, 175, 200]}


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


def golden(x, y, k, r, px, py, bx, by, ign, beyond='clamp'):
    """`tools/radius_ref.py` 的 `wrap-attr-global-scan` 单元（独立实现，逐条对齐）。

    候选池 = 全部 n 点；扫描序 = `ptr_x[b_eff]` 起、回绕；first-K 按扫描序；
    空槽 `(-1,-1)`；`row0 = i`；`row1` = 全局 j；`ignore_same` 剔除全局 `j == i`；
    `d2` 逐维 fp32 顺序累加；判据 `d2 <= r*r`；`r <= 0` ⇒ 整段 `(-1,-1)`。
    `beyond='clamp'`：`b >= bx` 时用末批（**基线 `RadiusRunSegVec` L2960 的写法**，
    父包在判题机上 8/8 Pass ⇒ 本包必须与它同判）。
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
        if b >= bx:
            if beyond == 'empty':
                continue
            xb = bx - 1
        else:
            xb = b
        xf = int(px[xb])
        if xf < 0:
            xf = 0
        if xf > n:
            xf = n
        seq = np.concatenate((np.arange(xf, n, dtype=np.int64),
                              np.arange(0, xf, dtype=np.int64)))
        xs = x[seq]
        d2 = np.zeros(n, dtype=np.float32)
        for dd in range(dim):
            t = (xs[:, dd] - y[i, dd]).astype(np.float32)
            d2 = (d2 + (t * t).astype(np.float32)).astype(np.float32)
        hit = np.flatnonzero(d2 <= r2)
        abs_j = seq[hit]
        if ign:
            abs_j = abs_j[abs_j != i]
        abs_j = abs_j[:k]
        if abs_j.size:
            out0[i, :abs_j.size] = i
            out1[i, :abs_j.size] = abs_j
    return out0.reshape(-1), out1.reshape(-1)


def write_case(path, n, m, d, k, r, ign, fp16, bx, by, bn, x, y, py):
    esz = 2 if fp16 else 4
    if fp16:
        xb = x.astype(np.float16).tobytes()
        yb = y.astype(np.float16).tobytes()
    else:
        xb = x.astype(np.float32).tobytes()
        yb = y.astype(np.float32).tobytes()
    px = [int(n * i // bx) for i in range(bx + 1)]
    assert len(py) == by + 1 and py[0] == 0 and py[-1] == m
    lines = ['%d %d %d %d %.9g %d %d %d %d %d' % (n, m, d, k, r, ign, fp16, bx, by, bn),
             ' '.join(str(v) for v in px),
             ' '.join(str(v) for v in py),
             'HEX ' + xb.hex().upper(),
             'HEX ' + yb.hex().upper()]
    with io.open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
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
    rows, tot = [], None
    for ln in err.splitlines():
        if ln.strip().startswith('core '):
            d = {}
            for part in ln.split('|')[1].split():
                if '=' in part:
                    key, val = part.split('=', 1)
                    try:
                        d[key] = int(val)
                    except ValueError:
                        pass
            d['bid'] = int(ln.split()[1])
            d['ok'] = int(ln.split('ok=')[1].split()[0])
            d['seg'] = int(ln.split('seg=')[1].split()[0])
            d['nq'] = int(ln.split('nq=')[1].split()[0])
            rows.append(d)
        elif ln.strip().startswith('SUM:'):
            tot = ln.strip()
    return rows, tot


def run(exe, cf, of):
    return subprocess.run([exe, cf, of], capture_output=True, text=True,
                          encoding='utf-8', errors='replace')


def main():
    exB = compose(PKG, False, 'B')
    exM = compose(PKG, True, 'M')
    exP = compose(PARENT, False, 'P')
    bad = 0
    print('')
    print('%-30s %-6s %-5s %-6s %-5s %-5s %-5s %-6s %s' %
          ('case', 'diffB', 'miss', 'diffP', 'PB', 'diffM', 'enter', 'SUMok', 'per-core ok/seg/nq'))
    for (name, n, m, d, k, r, dt, bx, by, ign, kind) in CASES:
        x, y = gen(name, n, m, d, dt)
        fp16 = 1 if dt == 'f16' else 0
        py = EMPTY_BY.get(name) or [int(m * i // by) for i in range(by + 1)]
        cf = os.path.join(OUTD, '_case_%s.txt' % name)
        px = write_case(cf, n, m, d, k, r, ign, fp16, bx, by, BN, x, y, py)
        g0, g1 = golden(x, y, k, r, px, py, bx, by, ign)
        outs = {}
        for tag, exe in (('B', exB), ('M', exM), ('P', exP)):
            of = os.path.join(OUTD, '_out_%s.%s.txt' % (name, tag))
            p = run(exe, cf, of)
            if p.returncode != 0:
                print('%-30s RUN FAIL %s rc=%s' % (name, tag, p.returncode))
                sys.stderr.write((p.stderr or '')[-3000:])
                bad += 1
                outs = None
                break
            outs[tag] = (read_out(of), p.stderr)
        if not outs:
            continue
        (b0, b1), errB = outs['B']
        (m0, m1), _ = outs['M']
        (q0, q1), _ = outs['P']
        diff = int(np.count_nonzero(b0 != g0)) + int(np.count_nonzero(b1 != g1))
        diffP = int(np.count_nonzero(q0 != g0)) + int(np.count_nonzero(q1 != g1))
        pB = int(np.count_nonzero(q0 != b0)) + int(np.count_nonzero(q1 != b1))
        diffM = int(np.count_nonzero(m0 != b0)) + int(np.count_nonzero(m1 != b1))
        miss = int(np.count_nonzero(b0 == -424242)) + int(np.count_nonzero(b1 == -424242))
        rows, tot = parse_stats(errB)
        canary = 0
        if tot and 'canary_bad=' in tot:
            canary = int(tot.split('canary_bad=')[1].split()[0])
        nEnter = sum(1 for rw in rows if rw['ok'] == 1)
        nSeg = sum(1 for rw in rows if rw['seg'] == 1)
        sumNq = sum(rw['nq'] for rw in rows)
        cells = ' '.join('%d:%d/%d/%d' % (rw['bid'], rw['ok'], rw['seg'], rw['nq'])
                         for rw in rows if rw['ok'] == 1)
        print('%-30s %-6d %-5d %-6d %-5d %-5d %-5d %-6s %s' %
              (name, diff, miss, diffP, pB, diffM, nEnter,
               'Y' if sumNq == m else '%d/%d' % (sumNq, m), cells if nEnter else '-'))
        # ---- 判据 ----
        ok = (diff == 0 and miss == 0 and sumNq == m and canary == 0)
        ok = ok and diffP == 0 and pB == 0           # C) 与父包逐槽同 + 与 golden 同
        if kind == 'fb':
            ok = ok and nEnter == 0 and diffM == 0   # 跨核一致：全体回落，变异体不可达
        elif bx > 1:
            ok = ok and nEnter == BN and nSeg == BN and diffM > 0
            ok = ok and all(rw['gmsk'] > 0 for rw in rows if rw['nq'] > 0)
        else:
            ok = ok and nEnter == BN and nSeg == 0 and diffM == 0
            ok = ok and all(rw['gmsk'] > 0 for rw in rows if rw['nq'] > 0)
        if VERBOSE and not ok:
            print('    rows=%r\n    tot=%r' % (rows, tot))
        if not ok:
            bad += 1
            print('    !! FAIL  diffB=%d miss=%d diffP=%d PB=%d diffM=%d enter=%d/%d seg=%d sumNq=%d/%d canary=%d'
                  % (diff, miss, diffP, pB, diffM, nEnter, BN, nSeg, sumNq, m, canary))
    print('')
    print('RESULT: %s   (%d 个用例不合格 / 共 %d)' %
          ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
