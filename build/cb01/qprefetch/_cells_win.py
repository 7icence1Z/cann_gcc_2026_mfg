# -*- coding: utf-8 -*-
"""v1350 窗口用例（第三版机制：Rows 抄进 u.ys / Group 从 u.ys 读）。

门 = `celSize <= 512`（**本格命中查询数**），不是 `length`/`first`/`a.m`
⇒ 常设 8 个 cells 用例（m 5e3~2e4，单格 size 56~162）**都在门内**，但常设门禁全跑 `bn=1`、
且本机从不打印执行计数，所以下面这套列必须自己造。

五列（都从源码字符串在内存里改，写 `_win/_ctrl_*.cpp` 临时编译，**不落盘成第二个包**）：

| 列 | 构建 | 判什么 |
|---|---|---|
| A | `v940-c2vec`（父包） | 基准 |
| B | `v1350-qprefetch`（本包） | 必须与 A **逐字节相同** |
| G | v1350 源码在 `RadiusCellGroup` 前导**无条件毒化** `u.ys` | `A!=G` ⇒ 臂与 Group 前导真执行 |
| P | v1350 源码在快路读处 **+1000** | `A!=P` ⇒ 快路真读了 `u.ys` |
| W | v1350 源码把写侧 `found` 换成 `local`（负对照） | `A!=W` ⇒ 那个下标真的被用上；若 A==W ⇒ 该量没被用 |

`size` 列来自 numpy 复刻（`build/cb01/c5x/cov_bn40.py` 的分区模型，`cuts_of/bin_of` 逐行复刻内核
L1729–1774；rng 用 `case_of` 同一个 `default_rng(seed)` 先 draw n 点再 draw m 点）⇒ `Σsize == m` 校验。
**快路查询数 = Σ size(cell) 中 size≤512 的那些**（门是按格判的）。

用法: python -X utf8 -B build/cb01/qprefetch/_cells_win.py
"""
import importlib.util
import io
import os
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUTD = os.path.join(HERE, '_win')
os.makedirs(OUTD, exist_ok=True)
spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

LIT = 'const bool ubQ = (celSize <= 512);'
PRISTINE = 'p[d] = u.ys.GetValue(d*512+first+q);'
ANCHOR = '        u.counts.SetValue(q,0);\n    }\n    int used=0;'
WB = 'u.ys.SetValue(d*512+found, u.plane(d).GetValue(local));'
WPOISON = ('if (found < 512) {\n                for (int d=0; d<DD; ++d) { u.ys.SetValue(d*512+q, p[d]); }'
           '\n            }')


def model():
    p = os.path.join(ROOT, 'build', 'cb01', 'c5x', 'cov_bn40.py')
    head = io.open(p, encoding='utf-8').read().split('\ndef main(')[0]
    ns = {'__name__': 'covmodel'}
    exec(compile(head, p, 'exec'), ns)
    return ns


M = model()


def cell_sizes(n, m, d, half, seed):
    """→ (nc, sizes[list], spread_ok)"""
    rng = np.random.default_rng(seed)
    M['cloud'](rng, n, d, half)                      # gx：必须 draw，保持 rng 状态与 case_of 一致
    gy = M['cloud'](rng, m, d, half)                 # gy：查询坐标
    nc, w = M['width_of'](n, d)
    bins = []
    for dd in range(d):
        cuts, sp = M['cuts_of'](gy, dd, w, m)
        if not sp:
            return nc, None, False
        bins.append(M['bin_of'](gy, dd, cuts, w[dd]))
    cid = bins[0] + w[0] * bins[1]
    if d == 3:
        cid = cid + (w[0] * w[1]) * bins[2]
    sizes = np.bincount(cid, minlength=nc)[:nc]
    return nc, [int(s) for s in sizes], True


def src_of(pkg):
    return io.open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                   encoding='utf-8').read()


def compose(pkg, tag, src=None):
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if src is None:
        core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg,
                                                'op_kernel', 'radius.cpp'))
    else:
        tmp = os.path.join(OUTD, '_ctrl_%s.cpp' % tag)
        io.open(tmp, 'w', encoding='utf-8', newline='\n').write(src)
        core = ab.SIM.extract_core(tmp)
    parts = ['// 自动生成，勿手改（build/cb01/qprefetch/_cells_win.py） %s %s' % (pkg, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe


# name, n, m, d, k, r, dtype, 备注
CASES = [
    ('w-m2048',        40960, 2048,  2, 8,  6.0, 'f32', ''),
    ('w-m8192',        40960, 8192,  2, 8,  6.0, 'f32', ''),
    ('w-m12288',       40960, 12288, 2, 8,  6.0, 'f32', ''),
    ('w-m16384',       40960, 16384, 2, 8,  6.0, 'f32', ''),
    ('w-m20000',       40960, 20000, 2, 8,  6.0, 'f32', ''),
    ('w-m20480',       40960, 20480, 2, 8,  6.0, 'f32', 'slab 边界档'),
    ('w-m24000',       40960, 24000, 2, 8,  6.0, 'f32', '`size`≈600 超容量档'),
    ('judge-c4like',   20000, 25757, 2, 64, 6.0, 'f32', 'c4 同形 n/nm/k'),
    ('judge-c5like',   61440, 5148,  3, 64, 6.0, 'f16', 'c5 同形 n/nm/k/dtype'),
]


def main():
    print('== v1350 第三版：门 = celSize <= 512（每格命中查询数） ==')
    a = compose('v940-c2vec', 'A')
    b = compose('v1350-qprefetch', 'B')
    src = src_of('v1350-qprefetch')
    assert src.count(LIT) == 1 and src.count(PRISTINE) == 1, (src.count(LIT), src.count(PRISTINE))
    assert src.count(ANCHOR) == 1 and src.count(WB) == 1, (src.count(ANCHOR), src.count(WB))
    g = compose('v1350-qprefetch', 'G', src.replace(
        ANCHOR, '\n        for (int d=0; d<DD; ++d) { u.ys.SetValue(d*512+q, p[d]+1000.0f); }' + ANCHOR, 1))
    p = compose('v1350-qprefetch', 'P', src.replace(PRISTINE,
                                                    'p[d] = u.ys.GetValue(d*512+first+q) + 1000.0f;'))
    w = compose('v1350-qprefetch', 'W', src.replace(
        WB, 'u.ys.SetValue(d*512+local, u.plane(d).GetValue(local));'))
    print('  五列编译 OK：A=父 B=本包 G=臂内毒化 P=读毒化 W=下标毒化（负对照）\n')

    print('  ' + ' | '.join(['用例', 'm', 'nc', 'size 均/最大', '快路/回退', 'A==B',
                             '臂', '快路真跑', 'W列', '判定']))
    bad = 0
    tot_fast = tot_slow = 0
    for (name, n, m, d, k, r, dt, note) in CASES:
        seed = 11
        nc, sizes, sp = cell_sizes(n, m, d, 400, seed)
        if sizes is None:
            print('  %-14s spread=False，进不了臂' % name)
            continue
        assert sum(sizes) == m, (name, sum(sizes), m)
        fast_pred = sum(s for s in sizes if s <= 512)
        slow_pred = m - fast_pred
        tot_fast += fast_pred
        tot_slow += slow_pred
        _nm, cs = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                             same=False, half=400)
        o = {}
        for tag, exe in (('A', a), ('B', b), ('G', g), ('P', p), ('W', w)):
            o[tag], _e = ab.run(exe, cs, os.path.join(OUTD, '%s.%s.txt' % (name, tag)), 1)
        if None in o.values():
            print('  %-14s 运行失败' % name)
            bad += 1
            continue
        eq = o['A'] == o['B']
        arm = o['A'] != o['G']
        fast = o['A'] != o['P']
        wrong = o['A'] != o['W']
        # 预测：快路跑 ⟺ 臂进了 且 至少一格装得下
        want_fast = arm and fast_pred > 0
        # W（下标毒化）要可观测：快路真跑 且 格跨多个 slab（单 slab 时 found==local，毒化不可见）
        want_w = fast and m > 2048
        ok = eq and (fast == want_fast) and ((not want_w) or wrong)
        if not ok:
            bad += 1
        print('  %-14s | %-5d | %-3d | %d/%-4d | %-5d/%-5d | %-4s | %-4s | %-4s | %-5s | %s'
              % (name, m, nc, sum(sizes) // len(sizes), max(sizes), fast_pred, slow_pred,
                 eq, arm, '✔' if fast else '·', '✔' if wrong else '·',
                 '' if ok else '<<< 不符 ' + note))
    print('')
    print('  合计（复刻口径）：快路查询 %d / 回退查询 %d' % (tot_fast, tot_slow))
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL (%d 条)' % bad))
    return 0 if bad == 0 else 1


sys.exit(main())
