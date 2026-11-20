# -*- coding: utf-8 -*-
"""[v230] 归因分析：v230 kernel 到底差在哪一格、差在哪几个槽。

输入 = build/_v230_cells/{caseNN.txt,outNN.txt}（锁内 cell_diff 产物，已拷出共享目录）。
输出：每用例每格的错元素数 + 分岔用例的逐槽对照。
只读 tools/radius_ref.py，不改任何 tools/。
"""
import importlib.util
import io
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
CELLS = os.path.join(ROOT, 'build', '_v230_cells')
LOG = os.path.join(ROOT, 'build', '_v230_analysis.log')

spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
REF = importlib.util.module_from_spec(spec)
spec.loader.exec_module(REF)

PLAN = [
    dict(n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0, ignore_same=False),
    dict(n=60, m=20, d=3, bx=1, by=1, k=8, r=1.0, ignore_same=True),
    dict(n=80, m=24, d=2, bx=2, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=80, m=24, d=2, bx=3, by=3, k=4, r=1.0, ignore_same=True),
    dict(n=50, m=18, d=2, bx=2, by=3, k=4, r=1.0, ignore_same=False),
    dict(n=50, m=18, d=2, bx=3, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=3, m=5, d=2, bx=4, by=4, k=2, r=2.0, ignore_same=False),
    dict(n=12, m=6, d=2, bx=2, by=2, k=32, r=5.0, ignore_same=False),
    dict(n=40, m=10, d=2, bx=2, by=2, k=6, r=0.0, ignore_same=False),
    dict(n=64, m=16, d=3, bx=2, by=2, k=4, r=1.0, ignore_same=True, dtype='f16'),
    dict(n=100, m=8, d=2, bx=5, by=5, k=3, r=1.2, ignore_same=False),
    dict(n=7, m=1, d=2, bx=1, by=1, k=1, r=10.0, ignore_same=False),
]

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def main():
    names = [c['name'] for c in REF.MATRIX]
    tot = {n: 0 for n in names}
    rows = []
    for i, kw in enumerate(PLAN):
        cp = os.path.join(CELLS, 'case%02d.txt' % i)
        op = os.path.join(CELLS, 'out%02d.txt' % i)
        case = REF.load_case(cp)
        got = REF.load_out(op)
        row = {}
        for c in REF.MATRIX:
            want = REF.golden(case, c)
            row[c['name']] = -1 if got.shape != want.shape else int((got != want).sum())
            tot[c['name']] += max(0, row[c['name']])
        rows.append((i, kw, case, got, row))

    say('=' * 96)
    say('每用例：与目标两格 / 最接近格 的错元素数')
    say('=' * 96)
    for i, kw, case, got, row in rows:
        px = np.asarray(case.ptr_x)
        py = np.asarray(case.ptr_y)
        ptr_eq = np.array_equal(px, py)
        best = min(row.items(), key=lambda kv: (kv[1] < 0, kv[1]))
        say('case%02d bx=%d by=%d n=%d m=%d d=%d k=%d r=%-4g ign=%d  ptr_eq=%-5s '
            'wrap-global=%d  wrap-attrlocal=%d  wrap-equalbatch=%d  best=%s(%d)'
            % (i, kw['bx'], kw['by'], kw['n'], kw['m'], kw['d'], kw['k'], kw['r'],
               int(kw['ignore_same']), ptr_eq,
               row['wrap-global-global-scan'],
               row['wrap-attrlocal-global-scan'],
               row['wrap-equalbatch-global-scan'],
               best[0], best[1]))
    say('')
    say('两格（wrap-global-global-scan vs wrap-attrlocal-global-scan）在本地样本上'
        '是否逐元素相同：')
    dis = []
    for i, kw, case, got, row in rows:
        pa = REF.golden(case, 'wrap-global-global-scan')
        pb = REF.golden(case, 'wrap-attrlocal-global-scan')
        d = int((pa != pb).sum())
        if d:
            dis.append((i, d))
        say('  case%02d  diff=%d  %s' % (i, d, '← 能分辨' if d else '同（不可分辨）'))
    say('')
    say('⇒ 能分辨这两格的用例：%s'
        % (', '.join('case%02d(%d 元素)' % t for t in dis) if dis else '一条都没有'))

    # ---- 逐槽定位：对我们的 kernel 错在哪些槽
    say('')
    say('=' * 96)
    say('全格累计（升序，前 10）')
    say('=' * 96)
    order = sorted(tot.items(), key=lambda kv: (kv[1] < 0, kv[1]))
    for n, v in order[:10]:
        say('  %-40s %d' % (n, v))
    say('')
    for i, kw, case, got, row in rows:
        if row['wrap-global-global-scan'] == 0:
            continue
        say('=' * 96)
        say('case%02d 与 wrap-global-global-scan 不同：%d 个元素'
            % (i, row['wrap-global-global-scan']))
        say('=' * 96)
        want = REF.golden(case, 'wrap-global-global-scan')
        k = int(case.k)
        m = int(case.y.shape[0])
        px = np.asarray(case.ptr_x, dtype=np.int64)
        py = np.asarray(case.ptr_y, dtype=np.int64)
        for s in range(want.shape[1]):
            if got[0, s] == want[0, s] and got[1, s] == want[1, s]:
                continue
            q = s // k
            b = int(np.searchsorted(py, q, side='right')) - 1
            b = min(max(b, 0), py.size - 2)
            xb = int(px[b]) if b < px.size - 1 else 0
            say('  slot=%-4d q=%-3d kth=%-2d  b=%-2d xb=%-3d  got=(%d,%d) want=(%d,%d)'
                % (s, q, s % k, b, xb, got[0, s], got[1, s], want[0, s], want[1, s]))
        # 该查询整条列表对照
        qs = sorted({(s // k) for s in range(want.shape[1])
                     if got[0, s] != want[0, s] or got[1, s] != want[1, s]})
        for q in qs[:4]:
            g = got[1, q * k:(q + 1) * k].tolist()
            w = want[1, q * k:(q + 1) * k].tolist()
            say('     q=%-3d got.row1=%-22s want.row1=%-22s' % (q, g, w))
    say('')

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    data = open(LOG, 'rb').read()
    assert b'\r' not in data
    print('[log] build/_v230_analysis.log')
    return 0


if __name__ == '__main__':
    sys.exit(main())
