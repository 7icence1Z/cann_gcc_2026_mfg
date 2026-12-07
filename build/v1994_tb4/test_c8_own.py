# -*- coding: utf-8 -*-
"""入口级测试 v1990-us4-c8c2（`k % 8 != 0` 快路解锁 c8）。

为什么必须另建本脚本（AGENTS.md §9 第 20 条 / §4(d-2)）：
  * `build/research/2dtile/drv.cpp` 直接调 `RadiusRunRange<DD, FP16>`，**绕过 `radius()` 入口**
    ⇒ 本包唯一改动（入口 `fastOK` 里 `k%8!=0` 那一支）在五道常设门禁上**零覆盖**；
  * 五道门禁都跑 `bn=1`，而本改动依赖「跨核一致容量闸 / 端点 `qa` 对齐」，`bn=1` 时退化看不见。

本脚本做什么：
  1. 把 `op_kernel/radius.cpp` 的 [CORE-BEGIN]..[CORE-END] **加** [CORE-END] 之后的入口段
     （`KernelRadius` + `radius<DT_X, SMALL_US>`）拼成一个 TU；平台符号用 STUB 段补齐；
  2. 编两列：`B`（原样）/ `M`（毒化压实掩码 bit0 的变异体）；
  3. 以判题拓扑 `bn=20` 逐核调用**真实入口** `radius<half|float, true>`；
  4. 与**独立写的朴素 golden**（题面口径：每条查询全量扫全部 n 点，first-K 按 j 升序，
     **不读 ptr_x/ptr_y** —— AGENTS.md §0.8 第 2 条）逐槽对拍；
  5. 报每核 `ok=0/1`、`nq`、`Σnq == m`、shim 计数器增量（证明新分支真的执行过，非空炮）。

判据：
  A) 6 个用例 `diff=0`、`miss=0`（`B` 列）；
  B) `Σnq == m`、`canary_bad=0`；
  C) 4 个 c8 用例：**全部 20 核** `ok=1` 且 `gmsk>0`；`m=500 k=40` 对照：**全部 20 核** `ok=0`
     （跨核一致铁律：要么全进、要么全退）；
  D) 变异体 `M`：4 个 c8 用例**必须与 B 不同**（证明压实分支承载语义 ⇒ 非空炮）、
     c1/c7 两个用例**必须与 B 逐字节相同**（证明 `k%8==0` 支未被改动）。

用法： python -B build\\v1990_us4\\test_v1990.py [-v]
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
PKG = 'v1994-all8-c8-c6tb4'   # [v1994] 只把被测包名换成新包，其余逐字未改
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = HERE
VERBOSE = '-v' in sys.argv

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

STUB = r'''
// ===================== 平台符号 STUB（入口段需要、shim 不提供） =====================
// 真机上这些来自 CANN 的 kernel 框架/tiling 头；本地 TU 里由本段补齐。
// 依据：kernel 头 L43-44 的注释「判题机 clang 报 use of undeclared identifier 'GetBlockNum'
//   ⇒ 本文件之后只在**全局作用域**调 GetBlockNum/GetBlockIdx」——我们正是把它放在全局作用域。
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
// shim2dt.h 的 HardEvent 枚举没有 MTE2_S（入口那段 48 B tiling DMA 才用到它；本地替身的语义
//   都是"排干"）⇒ 用等效事件 MTE2_V 顶替，只影响本地计数器口径，不影响语义。
#define MTE2_S MTE2_V
// 原文件的 `namespace {` 在 [CORE-BEGIN] **之外**（L52 vs L59）⇒ 拼 TU 时必须自己开；
//   闭合处正是入口段开头的 `}  // namespace`（L3211）。
namespace {
'''


def compose(mutant, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(os.path.join(HERE, 'drvE.cpp'), encoding='utf-8') as f:
        drv = f.read()
    with io.open(KERNEL, encoding='utf-8') as f:
        src = f.read()
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    tail = src.split(END, 1)[1]           # `}  // namespace` + KernelRadius + 入口 radius()
    if mutant:
        old = '    mkp.SetValue(r * prow + prow - 1u, lastb);\n    }\n'
        new = ('    mkp.SetValue(r * prow + prow - 1u, lastb);\n    }\n'
               '    mkp.SetValue(0u, (uint8_t)0u);   // [MUTANT] 抹掉压实掩码 bit0 => 首槽丢、全体右移\n')
        assert core.count(old) == 1, '变异锚点变了：%d' % core.count(old)
        core = core.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/v1990_us4/test_v1990.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        STUB, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, tail, drv,
    ]
    tu = os.path.join(OUTD, '_tuE_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_simE_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w',
                        '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel'),
                        '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: _simE_%s.exe   (tu %d B)' % (tag, len('\n'.join(parts))))
    return exe


# ---------------------------------------------------------------------------
# 用例：name, n, m, d, k, r, dtype, bx, by, must_fallback
#   c1 = d3/f32/m=75/k=32；c7 = d3/f16/m=75/k=32（两者 k%8==0 ⇒ 走父包原判，必须逐字节不变）
#   c8 = d2/f16/by>1/k%8!=0（本包唯一新增的那一支）
#   对照 = m=500/k=40（`nq=25 > 16` ⇒ 父包容量闸拒 ⇒ 全体回落 Process，验「跨核一致」）
# ---------------------------------------------------------------------------
CASES = [
    ('c1-d3-f32-m75-k32',     1024,  75, 3, 32, 0.50, 'f32', 1, 1, False),
    ('c7-d3-f16-m75-k32',     1024,  75, 3, 32, 0.50, 'f16', 1, 1, False),
    ('c8-by4-d2-f16-m200-k10', 512, 200, 2, 10, 0.15, 'f16', 1, 4, False),
    ('c8-by4-d2-f16-m328-k7',  768, 328, 2,  7, 0.12, 'f16', 1, 4, False),
    ('c8-by8-d2-f16-m256-k20', 640, 256, 2, 20, 0.15, 'f16', 1, 8, False),
    ('fb-by1-d2-f16-m500-k40', 1000, 500, 2, 40, 0.10, 'f16', 1, 1, True),
]
BN = 20


def gen(name, n, m, d, r, dtype):
    """造点云（与常设套件同口径：名字 crc32 派生种子 ⇒ 逐字节可复现）。"""
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.RandomState(seed)
    x = rng.random_sample((n, d)).astype(np.float32)
    y = rng.random_sample((m, d)).astype(np.float32)
    if dtype == 'f16':
        x = x.astype(np.float16).astype(np.float32)
        y = y.astype(np.float16).astype(np.float32)
    return x.astype(np.float32), y.astype(np.float32)


def golden(x, y, k, r, chunk=64):
    """题面朴素全量扫（独立实现，**不读 ptr_x/ptr_y**）。

    d2 按 (a0^2 + a1^2) + a2^2 的**顺序**逐维累加 fp32（与 kernel 的求和顺序一致），
    命中判据 d2 <= r*r，按 j 升序遍历、取前 K 个。
    """
    n = x.shape[0]
    m = y.shape[0]
    dim = x.shape[1]
    rr = np.float32(r) * np.float32(r)
    o0 = np.full((m, k), -1, dtype=np.int64)
    o1 = np.full((m, k), -1, dtype=np.int64)
    for s in range(0, m, chunk):
        e = min(m, s + chunk)
        acc = np.zeros((e - s, n), dtype=np.float32)
        for dd in range(dim):
            t = (x[None, :, dd] - y[s:e, None, dd]).astype(np.float32)
            acc = (acc + (t * t).astype(np.float32)).astype(np.float32)
        ms = acc <= rr
        for ii in range(e - s):
            js = np.nonzero(ms[ii])[0][:k]
            if js.size:
                o0[s + ii, : js.size] = s + ii
                o1[s + ii, : js.size] = js
    return o0.reshape(-1), o1.reshape(-1)


def write_case(path, n, m, d, k, r, ign, fp16, bx, by, bn, x, y):
    esz = 2 if fp16 else 4
    if fp16:
        xb = x.astype(np.float16).tobytes()
        yb = y.astype(np.float16).tobytes()
    else:
        xb = x.astype(np.float32).tobytes()
        yb = y.astype(np.float32).tobytes()
    px = [int(n * i // bx) for i in range(bx + 1)]
    py = [int(m * i // by) for i in range(by + 1)]
    lines = ['%d %d %d %d %.9g %d %d %d %d %d' % (n, m, d, k, r, ign, fp16, bx, by, bn),
             ' '.join(str(v) for v in px),
             ' '.join(str(v) for v in py),
             'HEX ' + xb.hex().upper(),
             'HEX ' + yb.hex().upper()]
    with io.open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    assert len(xb) == n * d * esz and len(yb) == m * d * esz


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
                    d[key] = int(val)
            d['bid'] = int(ln.split()[1])
            d['ok'] = int(ln.split('ok=')[1].split()[0])
            d['nq'] = int(ln.split('nq=')[1].split()[0])
            rows.append(d)
        elif ln.strip().startswith('SUM:'):
            tot = ln.strip()
    return rows, tot


def main():
    exB = compose(False, 'B')
    exM = compose(True, 'M')
    bad = 0
    print('')
    print('%-26s %-9s %-7s %-7s %-6s %-6s %s' %
          ('case', 'diffB', 'miss', 'diffM', 'enter', 'SUMok', 'per-core (ok/nq/gmsk)'))
    for (name, n, m, d, k, r, dt, bx, by, fb) in CASES:
        x, y = gen(name, n, m, d, r, dt)
        fp16 = 1 if dt == 'f16' else 0
        cf = os.path.join(OUTD, '_caseE_%s.txt' % name)
        write_case(cf, n, m, d, k, r, 0, fp16, bx, by, BN, x, y)
        g0, g1 = golden(x, y, k, r)
        outB = os.path.join(OUTD, '_outE_%s.B.txt' % name)
        outM = os.path.join(OUTD, '_outE_%s.M.txt' % name)
        pB = subprocess.run([exB, cf, outB], capture_output=True, text=True,
                            encoding='utf-8', errors='replace')
        pM = subprocess.run([exM, cf, outM], capture_output=True, text=True,
                            encoding='utf-8', errors='replace')
        if pB.returncode not in (0,) or pM.returncode not in (0,):
            print('%-26s RUN FAIL rcB=%s rcM=%s' % (name, pB.returncode, pM.returncode))
            sys.stderr.write((pB.stderr or '')[-2000:] + (pM.stderr or '')[-2000:])
            bad += 1
            continue
        b0, b1 = read_out(outB)
        m0, m1 = read_out(outM)
        d0 = int(np.count_nonzero(b0 != g0))
        d1 = int(np.count_nonzero(b1 != g1))
        diff = d0 + d1
        miss = int(np.count_nonzero(b0 == -424242)) + int(np.count_nonzero(b1 == -424242))
        diffM = int(np.count_nonzero(m0 != b0)) + int(np.count_nonzero(m1 != b1))
        rows, tot = parse_stats(pB.stderr)
        nEnter = sum(1 for rw in rows if rw['ok'] == 1)
        sumNq = sum(rw['nq'] for rw in rows)
        canary = 0
        if tot and 'canary_bad=' in tot:
            canary = int(tot.split('canary_bad=')[1].split()[0])
        cells = ' '.join('%d:%d/%d/%d' % (rw['bid'], rw['ok'], rw['nq'], rw['gmsk'])
                         for rw in rows)
        # ---- 判据 ----
        ok = (diff == 0 and miss == 0 and sumNq == m and canary == 0)
        if fb:
            # 对照：容量闸拒 ⇒ 全体回落 Process（跨核一致铁律），变异体结构上不可达 ⇒ 逐字节同
            ok = ok and nEnter == 0 and diffM == 0
        elif k % 8 == 0:
            # c1/c7：走父包原判 ⇒ 变异体（只在 kk8!=kk 支里）必须逐字节相同
            ok = ok and nEnter == BN and diffM == 0
            ok = ok and all(rw['gmsk'] > 0 for rw in rows if rw['nq'] > 0)
        else:
            # c8：全体进新支 + 变异体必须改变输出（非空炮）
            ok = ok and nEnter == BN and diffM > 0
            ok = ok and all(rw['gmsk'] > 0 for rw in rows if rw['nq'] > 0)
        if not ok:
            bad += 1
        print('%-26s %-9d %-7d %-7d %-6s %-6s %s' %
              (name, diff, miss, diffM, '%d/%d' % (nEnter, BN),
               '%d==%d' % (sumNq, m), cells if VERBOSE else '...'))
        if VERBOSE:
            print('    golden_hits=%d  B_first_diff=%s'
                  % (int(np.count_nonzero(g0 >= 0)),
                     'none' if diff == 0 else int(np.nonzero(b0 != g0)[0][0])))
        if tot:
            print('    %s' % tot)
    print('')
    print('RESULT: %s   (%d 个用例不合格 / 共 %d)' %
          ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
