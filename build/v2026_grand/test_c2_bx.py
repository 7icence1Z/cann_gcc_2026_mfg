# -*- coding: utf-8 -*-
"""入口级测试 `v2022-c2direct`（在 v2026-grand-us4-csr 上复跑；P 列 = v2025-us4-ultra）：`bx > 1`（c2）走零 V→S 的 `RadiusSmallDirect` 旋转臂。

为什么必须另建本脚本（AGENTS.md §9 第 20 条 / §4(d-2)）：
  * 本包唯一变量全部在**入口 `fastOK` 的 `segB`**（`tvBx == 1` → `tvBx == 1 || segB`）与
    `RadiusSmallDirect` 新增的 `multiB` 段循环里；五道常设门禁里 `_suite_seg.py` 直接调
    `RadiusRunRange`（`segRot` 走默认 false）⇒ 对入口那段**零覆盖**，`_suite_vec/cells/golden`
    的用例又全是 `n > 2048` ⇒ 对 `multiB` 也零覆盖（本包据此另建本脚本）；
  * 五道门禁全跑 `bn=1`，而本改动的"每核窗口 + `qa` 端点对齐 + 批号二分 + 跨核无缝"依赖
    "每核一段连续窗口 + 多核并行"，`bn=1` 时退化看不见。

本脚本做什么：
  1. 把 `op_kernel/radius.cpp` 的 [CORE-BEGIN]..[CORE-END] **加**上 `[CORE-END]` 之后的入口段
     （`KernelRadius` + `radius<DT_X, SMALL_US>`）拼成一个 TU（平台符号用 STUB 段补齐）。
     同一套拼接**同时**用于三个 TU：
        B = 本包原样；M = 本包变异体（`rb` 恒 0 ⇒ **关掉旋转**）；P = 父包 `v2019-c2logn-us4clean`。
  2. 以判题拓扑 `bn=20` 逐核**串行**调用真实入口 `radius<half|float, true>`；
  3. 与**独立写的朴素 golden** 逐槽对拍（`tools/radius_ref.py` 的 `wrap-attr-global-scan`：
     候选池 = **全部 n 点**，扫描序从 `ptr_x[b_eff]` 起并**回绕**，first-K 按扫描序，
     未命中槽 `(-1,-1)`、`row0 = i`、`row1` = 全局 `j`、`ignore_same` 剔除全局 `j == i`，
     `d2` 逐维 fp32 累加、判据 `d2 <= r*r`；`b >= bx` 时钳末批 —— 与 `RadiusRunSegVec` 同式）；
  4. 报每核 `ok=0/1 / seg / nq`、`Σnq == m`、`canary_bad`、shim 计数器增量。

判据（预登记，逐用例）：
  A) `diffB == 0` 且 `miss == 0`（B 列 vs golden）；`Σnq == m`；`canary_bad == 0`；
  B) `diffP == 0`（父包 vs golden）且 `PB == 0`（父包 vs 本包逐槽同）⇒ 语义未漂移；
  C) `expect == 'fire'` 的用例：全部 20 核 `ok=1 ∧ seg=1`、`gmsk > 0`、
     **`diffM > 0`（变异体必须与 B 不同 ⇒ 旋转真承载语义 ⇒ 新臂真跑了，不是空炮）**，
     且 `diffM >= m//2`（形状够稠密，逐查询都该变序）；
  D) `expect == 'nofire'` 的用例：全部核 `ok=0` 且 `diffM == 0`（证明关断闸生效、变异体不可达）。

用法： python -X utf8 -B build\\v2022_c2direct\\test_c2_bx.py [-v]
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
PKG = 'v2026-grand-us4-csr'
PARENT = 'v2025-us4-ultra'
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

# 变异锚点：把旋转起点钉成 0（= 完全关掉本包新增的按批旋转）。
MUT_OLD = '            int64_t rb = a.px[xb];\n'
MUT_NEW = '            int64_t rb = 0; (void)xb;   // [MUTANT] 关掉旋转\n'


def compose(pkg, mutant, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    # ===== [v2026 · 仅本地门禁] shim2dt.h 没有 `AscendC::SyncAll`，而 v2026 的 `DevSyncAll`
    #   薄壳要调它。本门禁恒 `bn=20`、c2 恒 `a.seg == true` ⇒ `RadiusGlobalCSR` 的入场门
    #   `a.seg || a.bn != 40` 在**任何屏障之前**就 `return false` ⇒ 本 stub 恒不被执行，
    #   只解决编译。口径与 build/v2023_csr/test_csr40.py 的真线程 SyncAll 无关（那道门才是屏障门禁）。
    shim += ('\n\n// [v2026-local] 仅本地占位，真机不编\n'
             'namespace AscendC { inline void SyncAll() {} }\n')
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
        '// 自动生成，勿手改（build/v2022_c2direct/test_c2_bx.py）  %s  %s' % (pkg, tag),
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
    print('  编译 OK: %-16s %-22s (tu %d B)' % (tag, pkg, len('\n'.join(parts))))
    return exe


# ---------------------------------------------------------------------------
# 用例：name, n, m, d, k, r, dtype, bx, by, ign, px, py, expect
#   px/py = None ⇒ 均匀切分（`n*i//bx` / `m*i//by`）；显式给出时用来造非 8 对齐的 `rb`、
#   空批、`rb == n` 等边界。`expect`：'fire' = 旋转臂必须真接管；'nofire' = 必须关断回落。
#   c2 形状（[REAL]）：`n < 2048`、`m ∈ (20,512)`、`k <= 32 ∧ k%8 != 0`、`D=2`、fp32、`bx > 1`。
# ---------------------------------------------------------------------------
CASES = [
    ('c2-bx4by4-k20',       1536, 200, 2, 20, 0.10, 'f32', 4, 4, 0, None, None, 'fire'),
    ('c2-pxn8-bx4by4-k20',  1536, 200, 2, 20, 0.10, 'f32', 4, 4, 0,
     [0, 381, 770, 1151, 1536], None, 'fire'),          # rb 非 8 对齐（0,381,770,1151）
    ('c2-n2048-bx2by2-k28', 2048,  64, 2, 28, 0.09, 'f32', 2, 2, 0, None, None, 'fire'),
    ('c2-n1000-px5-k9',     1000,  96, 2,  9, 0.15, 'f32', 4, 4, 0,
     [0, 5, 13, 21, 1000], None, 'fire'),               # 标记 ≤7 lane 标量补正 + n%64 != 0
    ('c2-bx2by6-k12-clamp', 1280, 180, 2, 12, 0.12, 'f32', 2, 6, 0, None, None, 'fire'),
    ('c2-bx6by2-k16',        900, 140, 2, 16, 0.18, 'f32', 6, 2, 0, None, None, 'fire'),
    ('c2-ign-bx2by2-k20',   1024,  64, 2, 20, 0.40, 'f32', 2, 2, 1, None, None, 'fire'),
    ('c2-k8-bx4by4-m60',    1536,  60, 2,  8, 0.50, 'f32', 4, 4, 0, None, None, 'fire'),
    ('c2-rbn-bx2by2',        800,  40, 2, 20, 0.20, 'f32', 2, 2, 0,
     [0, 800, 800], None, 'fire0'),                     # 批 1 的 rb == n ⇒ 旋转是恒等（变异体不可辨）
    ('c2-empty-batch-bx2by4', 1024, 180, 2, 20, 0.12, 'f32', 2, 4, 0,
     None, [0, 60, 60, 120, 180], 'fire'),              # py[1] == py[2] ⇒ 空批
    ('c2-f16-nofire',       1536, 200, 2, 20, 0.10, 'f16', 4, 4, 0, None, None, 'nofire'),
    ('c2-d3-nofire',        1536, 200, 3, 20, 0.10, 'f32', 4, 4, 0, None, None, 'nofire'),
    ('c2-n4097-nofire',     4097, 200, 2, 20, 0.10, 'f32', 4, 4, 0, None, None, 'nofire'),
    ('c2-ze8-nofire',       1024, 100, 2,  9, 0.15, 'f32', 2, 2, 0, None, None, 'nofire'),
]
BN = 20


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
    """`tools/radius_ref.py` 的 `wrap-attr-global-scan` 单元（独立实现，逐条对齐）。

    候选池 = 全部 n 点；扫描序 = `ptr_x[b_eff]` 起、回绕；first-K 按扫描序；
    空槽 `(-1,-1)`；`row0 = i`；`row1` = 全局 j；`ignore_same` 剔除全局 `j == i`；
    `d2` 逐维 fp32 顺序累加；判据 `d2 <= r*r`；`r <= 0` ⇒ 整段 `(-1,-1)`。
    `b >= bx` ⇒ 用末批（**`RadiusRunSegVec` L3520 的写法**，父包判题 8/8 Pass ⇒ 必须同判）。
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
        abs_j = seq[np.flatnonzero(d2 <= r2)]
        if ign:
            abs_j = abs_j[abs_j != i]
        abs_j = abs_j[:k]
        if abs_j.size:
            out0[i, :abs_j.size] = i
            out1[i, :abs_j.size] = abs_j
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
    print('%-26s %-6s %-5s %-6s %-5s %-6s %-6s %-6s %-5s %s' %
          ('case', 'diffB', 'miss', 'diffP', 'PB', 'diffM', 'enter', 'SUMok', 'can', 'per-core ok/seg/nq'))
    for (name, n, m, d, k, r, dt, bx, by, ign, px, py, expect) in CASES:
        x, y = gen(name, n, m, d, dt)
        fp16 = 1 if dt == 'f16' else 0
        if py is None:
            py = [int(m * i // by) for i in range(by + 1)]
        cf = os.path.join(OUTD, '_case_%s.txt' % name)
        px = write_case(cf, n, m, d, k, r, ign, fp16, bx, by, BN, x, y, py, px)
        g0, g1 = golden(x, y, k, r, px, py, bx, by, ign)
        outs = {}
        for tag, exe in (('B', exB), ('M', exM), ('P', exP)):
            of = os.path.join(OUTD, '_out_%s.%s.txt' % (name, tag))
            p = run(exe, cf, of)
            if p.returncode != 0:
                print('%-26s RUN FAIL %s rc=%s' % (name, tag, p.returncode))
                sys.stderr.write((p.stderr or '')[-3000:])
                bad += 1
                outs = None
                break
            outs[tag] = (read_out(of), p.stderr)
        if not outs:
            continue
        (b0, b1), errB = outs['B']
        (q0, q1), _ = outs['P']
        (m0, m1), _ = outs['M']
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
        print('%-26s %-6d %-5d %-6d %-5d %-6d %-6d %-6s %-5d %s' %
              (name, diff, miss, diffP, pB, diffM, nEnter,
               'Y' if sumNq == m else '%d/%d' % (sumNq, m), canary, cells if nEnter else '-'))
        # ---- 判据 ----
        ok = (diff == 0 and miss == 0 and sumNq == m and canary == 0)
        ok = ok and diffP == 0 and pB == 0            # B) 与父包逐槽同 + 与 golden 同
        live = [rw for rw in rows if rw['nq'] > 0]
        if expect in ('fire', 'fire0'):
            # C) 有查询的核必须**全部**接管（任何一个核回落 ⇒ 那格收益归零，AGENTS §20）；
            #    `nq == 0` 的核本来就该 return（入口那段 `nq <= 0` 直接返回）⇒ 记 ok=0 是对的。
            ok = ok and len(live) > 0
            ok = ok and all(rw['ok'] == 1 and rw['seg'] == 1 for rw in live)
            ok = ok and all(rw['ok'] == 0 for rw in rows if rw['nq'] == 0)
            if expect == 'fire':
                ok = ok and diffM > 0 and diffM * 2 >= m  # 旋转真承载语义（非空炮）
            else:
                ok = ok and diffM == 0   # 该用例 rb ∈ {0, n} ⇒ 旋转=恒等，变异体**必须**无差
            ok = ok and all(rw['gmsk'] > 0 for rw in live)
        else:
            ok = ok and nEnter == 0 and diffM == 0    # D) 关断闸生效、变异体不可达
        if VERBOSE and not ok:
            print('    rows=%r\n    tot=%r' % (rows, tot))
        if not ok:
            bad += 1
            print('    !! FAIL  diffB=%d miss=%d diffP=%d PB=%d diffM=%d enter=%d/%d seg=%d '
                  'sumNq=%d/%d canary=%d expect=%s'
                  % (diff, miss, diffP, pB, diffM, nEnter, len(live), nSeg, sumNq, m, canary, expect))
    print('')
    print('RESULT: %s   (%d 个用例不合格 / 共 %d)' %
          ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
