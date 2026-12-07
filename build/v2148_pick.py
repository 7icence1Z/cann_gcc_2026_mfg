# -*- coding: utf-8 -*-
"""[v2148] 快速探针：把候选夹具逐条跑 **T（本包）** 与 **P（父包）** 两列 bn=40，
只报"是否进场 CSR / 几何探针行数 / 运行成败"，用于挑选门禁用例。不写台账。
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('v2148v', os.path.join(HERE, 'v2148_verify.py'))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

EXE = {}
for c in ('T', 'P'):
    p = os.path.join(V.OUTD, '_v2148_%s.exe' % c)
    if not os.path.exists(p):
        raise SystemExit('缺 %s，先跑 build/v2148_verify.py --only=2' % p)
    EXE[c] = p

CANDS = [
    # name                 n      m      d  k   r    half dt    ign
    ('c4-a',           20480,   8192,   2, 32,  6.0, 400, 'f32', 1),
    ('c4-b',           20480,   4096,   2, 32,  6.0, 400, 'f32', 1),
    ('c4-c',           20480,   8192,   2, 32, 26.0, 400, 'f32', 1),
    ('c3-a',           16384,   1252,   2, 64,  6.0, 400, 'f16', 0),
    ('c3-b',           16384,   8192,   2, 64,  6.0, 400, 'f16', 0),
    ('c5-a',           32768,   4096,   3, 64,  6.0, 400, 'f16', 0),
    ('c5-b',           32768,   8192,   3, 64,  6.0, 400, 'f16', 0),
    ('c6-a',            4096,  32768,   2,  3,  6.0, 400, 'f32', 0),
    ('c6-b',            4096,   8192,   2,  8,  6.0, 400, 'f32', 0),
]


def tail(ee, k=2):
    ln = [x for x in (ee or '').split('\n') if x.strip()]
    return ' | '.join(x[:90] for x in ln[-k:])


for (name, n, m, d, k, r, half, dt, ign) in CANDS:
    nm = V.mk(name, n, m, d, k, r, half, ign, 0, dt)
    row = {}
    for c in ('T', 'P'):
        o = os.path.join(V.OUTD, 'P.%s.bn40.%s.txt' % (name, c))
        rr, ee = V.ab.run(EXE[c], nm, o, 40, 0, 0, 0)
        cores = [x for x in V.cores_of(ee) if 'q0' in x]
        g = V.geo_of(ee)
        row[c] = dict(ok=rr is not None, ncsr=sum(1 for x in cores if x.get('csr', 0)),
                      ncore=len(cores), ngeo=len(g), gb=sorted({x['bid'] for x in g}),
                      al=[x['al'] for x in g], ass=[x['as'] for x in g],
                      nb=[x['nb'] for x in g], ee=ee, out=rr)
    t, p = row['T'], row['P']
    same = (t['out'] is not None and p['out'] is not None and t['out'] == p['out'])
    print('%-6s n=%-6d m=%-6d d=%d k=%-3d ign=%d | T: ok=%-5s csr=%2d/%-2d geo=%-4d 核%-2d '
          'al[%s,%s] as[%s,%s] nbmx=%s | P: ok=%-5s csr=%2d/%-2d | B==P=%s'
          % (name, n, m, d, k, ign, t['ok'], t['ncsr'], t['ncore'], t['ngeo'], len(t['gb']),
             min(t['al']) if t['al'] else '-', max(t['al']) if t['al'] else '-',
             min(t['ass']) if t['ass'] else '-', max(t['ass']) if t['ass'] else '-',
             max(t['nb']) if t['nb'] else '-',
             p['ok'], p['ncsr'], p['ncore'], same))
    if not t['ok']:
        print('        T-err: %s' % tail(t['ee']))
    if not p['ok']:
        print('        P-err: %s' % tail(p['ee']))
