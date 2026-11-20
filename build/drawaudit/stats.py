# -*- coding: utf-8 -*-
"""语料刻度统计：每个语料/每个 sat 类别的 E = sum(M*K)（槽数）。

用途：把 audit.py 读到的"槽 N 个"换算成"占 E 的百分比"。
只读 index.tsv，不碰坐标，秒级。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORPORA = [
    ('old519', os.path.join(ROOT, 'build', 'check_v211', 'cases')),
    ('pairwise178', os.path.join(ROOT, 'build', 'covermatrix', 'cases')),
    ('full1800', os.path.join(ROOT, 'build', 'covermatrix', 'cases_full')),
]
lines = []


def P(s):
    lines.append(s)
    print(s)


def cls_of(tag):
    if '_edge_' in tag or tag.endswith('_edge'):
        return 'edge'
    if '_sparse_' in tag:
        return 'sparse'
    if '_sat_' in tag or tag.endswith('_sat'):
        return 'sat'
    return 'other'


for name, d in CORPORA:
    p = os.path.join(d, 'index.tsv')
    txt = io.open(p, encoding='utf-8-sig', newline='').read().split('\n')
    tot = dict(cases=0, E=0)
    by = {}
    degen = 0
    degen_rows = 0
    rz = dict(cases=0, E=0)
    tiny = dict(cases=0, E=0)
    for ln in txt:
        if not ln.strip() or ln.startswith('#'):
            continue
        f = ln.split('\t')
        if len(f) < 6:
            continue
        n, m, k = int(f[2]), int(f[3]), int(f[5])
        tag = f[1]
        E = m * k
        c = cls_of(tag) if name != 'old519' else 'old'
        b = by.setdefault(c, dict(cases=0, E=0, deg=0, degrows=0))
        b['cases'] += 1
        b['E'] += E
        tot['cases'] += 1
        tot['E'] += E
        bad = (n <= 0 or m <= 0 or k <= 0)
        if bad:
            b['deg'] += 1
            b['degrows'] += E
            degen += 1
            degen_rows += E
        if len(f) > 8 and not bad:
            try:
                rv = float.fromhex(f[8])
            except ValueError:
                rv = None
            if rv is not None and rv == 0.0:
                rz['cases'] += 1
                rz['E'] += E
            elif rv is not None and rv > 0.0:
                import numpy as _np
                with _np.errstate(over='ignore', invalid='ignore'):
                    if float(_np.float32(_np.float32(rv) * _np.float32(rv))) == 0.0:
                        tiny['cases'] += 1
                        tiny['E'] += E
    P('%s: 用例 %d 条   E=sum(M*K)=%d   其中退化 %d 条（占 E=%d，这些行 payload 是 "-"）'
      % (name, tot['cases'], tot['E'], degen, degen_rows))
    for c in ('sat', 'sparse', 'edge', 'other', 'old'):
        if c not in by:
            continue
        b = by[c]
        P('   [%-6s] 用例 %4d 条  E=%8d  非退化 E=%8d  退化 %d 条'
          % (c, b['cases'], b['E'], b['E'] - b['degrows'], b['deg']))
    P('   非退化 E 合计 = %d' % (tot['E'] - degen_rows))
    P('   r==0 非退化：用例 %d 条 E=%d (%.3f%% of 非退化 E)；0<r 且 r*r 下溢为 0：用例 %d 条 E=%d'
      % (rz['cases'], rz['E'], 100.0 * rz['E'] / max(1, tot['E'] - degen_rows),
         tiny['cases'], tiny['E']))

with io.open(os.path.join(ROOT, 'build', 'drawaudit', 'stats_out.txt'), 'w',
             encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(lines) + '\n')
sys.exit(0)
