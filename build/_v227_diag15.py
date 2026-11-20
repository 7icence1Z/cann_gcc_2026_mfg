# -*- coding: utf-8 -*-
"""[v227] 诊断 group_d case15（bx=by=4 d=3 f16 ign=1 k=5）的 10 处失配：是不是 d2 精确等距的 tie-break 差异。"""
import importlib.util
import io
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASE = os.path.join(ROOT, 'build', '_v227_io', 'cases', 'd15.txt')
OUT = os.path.join(ROOT, 'build', '_v227_io', 'cases', 'd15.v227.out.txt')
spec = importlib.util.spec_from_file_location('radius_ref',
                                              os.path.join(ROOT, 'tools', 'radius_ref.py'))
REF = importlib.util.module_from_spec(spec)
spec.loader.exec_module(REF)

BL = []


def say(s=''):
    print(s)
    BL.append(s)


c = REF.load_case(CASE) if hasattr(REF, 'load_case') else None
if c is None:
    raise SystemExit('no load_case')
got = REF.load_out(OUT)
want = REF.golden(c, 'wrap-pxbatch-global-distidx')
k = int(c.k)
m = int(c.y.shape[0])
say('case: n=%d m=%d d=%d k=%d r=%g ign=%s dtype=%s'
    % (c.x.shape[0], m, c.x.shape[1], k, c.r, c.ignore_same, c.dtype))
say('ptr_x=%s ptr_y=%s' % (list(c.ptr_x), list(c.ptr_y)))
say('总失配元素 = %d' % int((got != want).sum()))

x = np.ascontiguousarray(c.x, dtype=np.float32)
y = np.ascontiguousarray(c.y, dtype=np.float32)
n = int(x.shape[0])
dim = int(x.shape[1])
px = np.asarray(c.ptr_x, dtype=np.int64)
py = np.asarray(c.ptr_y, dtype=np.int64)
bx = int(px.size) - 1
by = int(py.size) - 1
r2 = np.float32(np.float32(c.r) * np.float32(c.r))

for i in range(m):
    g = [int(v) for v in got[1][i * k:(i + 1) * k]]
    w = [int(v) for v in want[1][i * k:(i + 1) * k]]
    if g == w:
        continue
    b = int(np.searchsorted(px, i, side='right')) - 1
    b = min(max(b, 0), bx - 1)
    xf = int(px[b]) if bx > 0 else 0
    yb = int(py[b]) if b < py.size else 0
    seq = np.concatenate((np.arange(xf, n, dtype=np.int64),
                          np.arange(0, xf, dtype=np.int64)))
    xs = x[seq]
    d2 = np.zeros(seq.size, dtype=np.float32)
    for dd in range(dim):
        t = xs[:, dd] - y[i, dd]
        d2 = np.float32(d2 + np.float32(t * t))
    msk = d2 <= r2
    if c.ignore_same:
        msk = msk & ((seq - xf) != (i - yb))
    hs = seq[msk]
    hd = d2[msk]
    order = np.argsort(hd, kind='stable')
    hs_w = hs[order]
    say('')
    say('query %-2d b=%d xf=%-2d yb=%-2d 命中 %d' % (i, b, xf, yb, hs.size))
    say('  参照 取前 k 后按 j 升序 = %s' % w)
    say('  v227                   = %s' % g)
    say('  参照的距离序前 k        = %s   d2=%s'
        % (list(hs_w[:k]), ['%.6f' % v for v in hd[order][:k]]))
    vals = {}
    for j, v in zip(hs.tolist(), hd.tolist()):
        vals.setdefault(v, []).append(j)
    dups = {v: js for v, js in vals.items() if len(js) > 1}
    say('  命中里精确等距的 d2 组: %s'
        % ({('%.6f' % v): js for v, js in dups.items()} if dups else '无'))
    # 第 k 名与第 k+1 名是否并列（这才影响"选哪 K 个"）
    if hs.size > k:
        say('  边界: 第%d名 d2=%.6f  第%d名 d2=%.6f  并列? %s'
            % (k, hd[order][k - 1], k + 1, hd[order][k],
               hd[order][k - 1] == hd[order][k]))
    say('  对称差 = %s'
        % sorted(set(g) ^ set(w)))

text = '\n'.join(BL) + '\n'
with io.open(os.path.join(ROOT, 'build', '_v227_diag15.log'), 'w',
             encoding='utf-8', newline='\n') as f:
    f.write(text)
