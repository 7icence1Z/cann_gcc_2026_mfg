# -*- coding: utf-8 -*-
"""诊断 2（列口径已修正：golden 的 g[0]=查询号 i、g[1]=点号 j）：
按内核同一算式复现桶界与窗口，判断漏点是「窗口没盖住」还是「扫描漏」."""
import importlib.util
import os
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')
sys.path.insert(0, SUITE)
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(SUITE, 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUTD = os.path.join(HERE, '_out')

name, tag = 'c6-k12-n8192-ru6', '_v36s'
n, m, k, r = 8192, 4320, 12, np.float32(6.0)
c = ab.case_of(name, n, m, 2, k, 6.0, ign=False, dtype='f32',
               seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
               nohit=False, same=False, bx=1, by=1, half=400)[1]
g = ab.REF.golden(c, rs.cell_name(c)).reshape(2, m, k)
raw = open(os.path.join(OUTD, 'F36_v36s_%s_b1.txt' % name), encoding='utf-8').read()
toks = raw.split()
got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, m, k)

X = np.asarray(c.x[:, 0], dtype=np.float32)
Y = np.asarray(c.x[:, 1], dtype=np.float32)
QX = np.asarray(c.y[:, 0], dtype=np.float32)
QY = np.asarray(c.y[:, 1], dtype=np.float32)

st = (n >> 3) if n > 16 else 1
idx = [st * t for t in range(8)]
xs0 = np.float32(X[0]); xs1 = np.float32(X[0])
for t in range(1, 8):
    v = np.float32(X[idx[t]])
    xs0 = min(xs0, v); xs1 = max(xs1, v)
c1 = np.float32(np.float32(0.5) * np.float32(xs0 + xs1))
c2 = np.float32(np.float32(0.5) * np.float32(xs0 + c1))
c3 = np.float32(np.float32(0.5) * np.float32(c1 + xs1))
print('xs0=%.6f xs1=%.6f  c2=%.6f c1=%.6f c3=%.6f' % (xs0, xs1, c2, c1, c3))
print('真 x 范围 %.6f .. %.6f   采样盖全=%s' % (X.min(), X.max(),
      (X.min() >= xs0) and (X.max() <= xs1)))

b_of = [np.where(X < c2)[0], np.where((X >= c2) & (X < c1))[0],
        np.where((X >= c1) & (X < c3))[0], np.where(X >= c3)[0]]
of = [0]
for b in b_of:
    of.append(of[-1] + ((len(b) + 7) & ~7))
print('桶大小 %s   of=%s' % ([len(b) for b in b_of], of))
pool = np.concatenate(b_of)
pset = {}

span = np.float32(xs1 - xs0)
inv = np.float32(np.float32(4.0) / span) if span > 0 else np.float32(0.0)

badq = sorted(set(int(q) for q in np.where(np.any(got != g, axis=0))[0]))
print('差异查询数 %d' % len(badq))
print('前 48 个差异查询: %s' % badq[:48])
print('差异查询 mod 8 分布: %s' % {g: sum(1 for q in badq if q % 8 == g) for g in range(8)})
print('差异查询 / 8 的组数: %d  组号前 20: %s' % (
    len(set(q // 8 for q in badq)), sorted(set(q // 8 for q in badq))[:20]))
acnt = (got[1] >= 0).sum(1)
gcnt = (g[1] >= 0).sum(1)
print('arm 命中数==0 的查询数 = %d ；其中 golden 有命中的 = %d' % (
    int((acnt == 0).sum()), int(((acnt == 0) & (gcnt > 0)).sum())))

nwin = nout = 0
ex = []
for qi in badq[:60]:
    for s in range(k):
        j = int(g[1, qi, s])
        if j < 0 or got[1, qi, s] == j:
            continue
        fl = np.float32(np.float32(QX[qi] - r - xs0) * inv)
        fh = np.float32(np.float32(QX[qi] + r - xs0) * inv)
        b0 = 0 if (fl <= 0) else (3 if fl >= 3 else int(fl))
        b1 = 0 if (fh <= 0) else (3 if fh >= 3 else int(fh))
        if b1 < b0: b1 = b0
        lo, hi = of[b0], of[b1 + 1]
        inwin = 1 if j in set(pool[lo:hi].tolist()) else 0
        nwin += inwin
        nout += 1 - inwin
        if len(ex) < 8:
            dx = np.float32(X[j] - QX[qi]); dy = np.float32(Y[j] - QY[qi])
            d2 = np.float32(np.float32(dx * dx) + np.float32(dy * dy))
            bucket = int(np.where(np.array([j in set(b.tolist()) for b in b_of]))[0][0])
            ex.append('q%d s%d gold(i,j)=(%d,%d) got=(%d,%d) xj=%.2f qx=%.2f b[%d,%d] inwin=%d d2=%.4f'
                      % (qi, s, int(g[0, qi, s]), j, int(got[0, qi, s]), int(got[1, qi, s]),
                         X[j], QX[qi], b0, b1, inwin, d2))
print('漏点：窗口内 %d / 窗口外 %d' % (nwin, nout))
# 关键判别：每查询「第一个 golden 命中」在池里的下标是否正好等于窗口起点 lo
pl = pool.tolist()
posof = {}
for i, jj in enumerate(pl):
    posof.setdefault(jj, i)
first_at_lo = 0
first_else = 0
for qi in badq:
    ih = [s for s in range(k) if g[1, qi, s] >= 0]
    if not ih:
        continue
    j0 = int(g[1, qi, ih[0]])
    fl = np.float32(np.float32(QX[qi] - r - xs0) * inv)
    fh = np.float32(np.float32(QX[qi] + r - xs0) * inv)
    b0 = 0 if (fl <= 0) else (3 if fl >= 3 else int(fl))
    lo = of[b0]
    p = posof.get(j0, -1)
    if p == lo:
        first_at_lo += 1
    elif p == lo + 1:
        pass
    else:
        first_else += 1
print('受影响查询里「首个命中恰在窗口起点」= %d，「不在起点」= %d' % (first_at_lo, first_else))
for e in ex:
    print('  ' + e)
