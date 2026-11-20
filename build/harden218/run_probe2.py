#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""run_probe2.py —— 三组补充探针（只写 build/harden218/）。

P1  r2 下溢的**边界**（r 小到什么程度才开始算错）
P2  v222 的 `k <= 128` 定长栈数组边界（k=128 安全 / k=129 静默换语义）
P3  **剔除基准随 bx 翻转**：同一份 x/y/ptr_y，只改 ptr_x 的划批，
    同一条查询的"自配对"从被剔除变成被保留 —— 单变量、可复现。
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np
import radius_ref as R
import h218

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

LOG = []
CELL_OWN = 'wrap-attrlocal-global-scan'
CELL_STMT = dict(window='wrap', excl='global', jframe='global', order='scan', batch='py')
CELL_DISTIDX = dict(window='wrap', excl='attrlocal', jframe='global',
                    order='distidx', batch='py')


def say(s):
    print(s)
    LOG.append(s)


def dump(tag, case):
    p = os.path.join(HERE, 'cases', tag + '.txt')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    R.dump_case(case, p)
    return p


def run1(exe, tag, case, cells, bn=1):
    p = dump(tag, case)
    outs = {}
    for b in (1, 3, 7, 40):
        op = os.path.join(HERE, 'cases', '%s.bn%d.out.txt' % (tag, b))
        r = h218.run(exe, p, op, bn=b)
        if r.returncode != 0:
            say('   bn=%d rc=%d %s' % (b, r.returncode, (r.stderr or '')[-200:]))
            continue
        outs[b] = R.load_out(op)
    say('%-30s N=%-4d M=%-4d D=%-2d K=%-4d BX=%-2d BY=%-2d r=%-9.4g ign=%d f16=%d'
        % (tag, case.x.shape[0], case.y.shape[0], case.x.shape[1], case.k,
           case.ptr_x.size - 1, case.ptr_y.size - 1, case.r,
           int(case.ignore_same), int(case.dtype == 'f16')))
    for cname in cells:
        want = R.golden(case, cname)
        label = cname if isinstance(cname, str) else 'STATEMENT-LITERAL(wrap,excl=global)'
        res = []
        for b, got in sorted(outs.items()):
            bad = got != want
            res.append('bn%d %d/%d' % (b, int(np.count_nonzero(np.any(bad, axis=0))),
                                       int(np.count_nonzero(bad))))
        say('   vs %-34s %s' % (label, '  '.join(res)))
    return outs


def main():
    # ---------- P1: r2 下溢边界 ----------
    say('## P1  r2 下溢边界（v218；x[0] 与 y[0] 完全重合 ⇒ 真值有 1 个命中）')
    exe, _ = h218.build(os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan',
                                     'op_kernel', 'radius.cpp'), tag='p2_v218')
    x = np.array([[0, 0, 0], [1, 0, 0], [2, 2, 0]], np.float32)
    y = np.array([[0, 0, 0]], np.float32)
    for r in (1e-30, 1e-25, 1.0e-23, 2.0e-23, 2.6e-23, 2.65e-23, 2.7e-23, 3.0e-23, 1e-22):
        r32 = np.float32(r)
        r2 = np.float32(r32 * r32)
        tag = 'P1-r%s' % ('%.3g' % r).replace('.', 'p').replace('-', 'm').replace('+', '')
        case = R.CASE(x=x, y=y, r=float(r), k=4,
                      ptr_x=np.array([0, 3], np.int64), ptr_y=np.array([0, 1], np.int64),
                      ignore_same=False, dtype='f32')
        outs = run1(exe, tag, case, [CELL_OWN])
        got = outs[1]
        say('   r=%-9.4g  float32(r*r)=%-12.6g  r2>0 ? %-5s  kernel row1=%s'
            % (r, float(r2), str(bool(r2 > np.float32(0.0))), got[1].tolist()))
    say('')

    # ---------- P2: v222 的 k <= 128 定长栈数组 ----------
    say('## P2  v222 `float bd[128]; int64_t bj[128];`（radius.cpp 里 `kRadiusDistCap = 128`）')
    k222 = os.path.join(ROOT, 'ops', 'radius', 'v222-wrapdistidx', 'op_kernel', 'radius.cpp')
    exe2, _ = h218.build(k222, tag='p2_v222')
    for k in (8, 128, 129, 4096):
        case = R.gen_case(61, 200, 6, d=3, bx=2, by=2, k=k, r=5.0, ignore_same=True)
        # 只比"选区/顺序"这一格（v222 自己声称的 distidx 语义）
        run1(exe2, 'P2-v222-K%d' % k, case, [CELL_DISTIDX])
    say('   ⇒ k<=128 与本包声称的 distidx 格逐元素相同；k>=129 静默退化为"扫描序前 K"')
    say('')

    # ---------- P3: 剔除基准随 bx 翻转 ----------
    say('## P3  同一份 x/y/ptr_y，只改 ptr_x 划批 ⇒ 自配对从"被剔除"变"被保留"')
    n = m = 20
    x = np.array([[float(i), 0.0] for i in range(n)], np.float32)
    y = x.copy()
    py = np.array([0, 10, 20], np.int64)          # by = 2，两份 ptr 完全相同
    for tag, px in (('P3a-bx1-px[0,20]', np.array([0, 20], np.int64)),
                    ('P3b-bx2-px[0,5,20]', np.array([0, 5, 20], np.int64)),
                    ('P3c-bx2-px[0,20,20]-emptyX1', np.array([0, 20, 20], np.int64))):
        case = R.CASE(x=x, y=y, r=0.01, k=2, ptr_x=px, ptr_y=py,
                      ignore_same=True, dtype='f32')
        outs = run1(exe, tag, case, [CELL_OWN, CELL_STMT])
        got = outs[1]
        sp = [(int(got[0, s]), int(got[1, s])) for s in range(got.shape[1])
              if got[0, s] >= 0 and got[0, s] == got[1, s]]
        filled = [s for s in range(got.shape[1]) if got[0, s] >= 0]
        say('   bn=1 填充槽=%d  其中 (row0==row1) 自配对槽=%d %s'
            % (len(filled), len(sp), sp[:12]))
    say('')

    txt = '\n'.join(LOG) + '\n'
    dst = os.path.join(HERE, 'PROBE2LOG.md')
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('\nwrote', dst)


if __name__ == '__main__':
    main()
