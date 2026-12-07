# -*- coding: utf-8 -*-
"""单用例逐行诊断：A 列 / B 列 / 暴力参考 三方对比，揪出第一处不一致的根因。"""
import importlib.util
import io
import os
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(HERE, 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

N, M, D, K, R, IGN, SEED, HALF = 8192, 512, 2, 64, 6.0, False, 11, 400
OUTD = os.path.join(HERE, 'v2264_stream')
case = os.path.join(OUTD, '_probe_case.txt')
_nm, c = ab.case_of('probe', N, M, D, K, R, ign=IGN, dtype='f16', seed=SEED, half=HALF)
ab.REF.dump_case(c, case)

res = {}
for tag in ('A', 'B'):
    exe = os.path.join(OUTD, '_v2264-c3-stream_%s.exe' % tag)
    out = os.path.join(OUTD, '_probe_out_%s.txt' % tag)
    p = subprocess.run([exe, case, out, '1', '40', '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert p.returncode == 0, (tag, p.returncode, (p.stderr or '')[:500])
    with io.open(out, encoding='utf-8') as f:
        t = f.read().split()
    E = int(t[0])
    res[tag] = [int(x) for x in t[1:]]
    assert len(res[tag]) == 2 * E, (tag, len(res[tag]), 2 * E)

# 手工复现 fixture（与 case_of 同一条 rng 流）
rng = np.random.default_rng(SEED)
gx = ab.cloud(rng, N, D, HALF)
gy = ab.cloud(rng, M, D, HALF)
hx = gx.astype(np.float16).astype(np.float32)
hy = gy.astype(np.float16).astype(np.float32)
r2 = np.float32(np.float32(R) * np.float32(R))

E = M * K
p0a, p1a = res['A'][:E], res['A'][E:]
p0b, p1b = res['B'][:E], res['B'][E:]


def ref_row(qi):
    dx = (hx[:, 0] - hy[qi, 0]).astype(np.float32)
    dy = (hx[:, 1] - hy[qi, 1]).astype(np.float32)
    d2 = (dx * dx + dy * dy).astype(np.float32)
    m_ = d2 <= r2
    js = np.nonzero(m_)[0]
    if IGN:
        js = js[js != qi]
    js = js[:K]
    row = [-1] * K
    row2 = [-1] * K
    for s, j in enumerate(js):
        row[s] = int(qi)
        row2[s] = int(j)
    return row, row2


bad = 0
for q in range(M):
    a0, a1 = p0a[q * K:(q + 1) * K], p1a[q * K:(q + 1) * K]
    b0, b1 = p0b[q * K:(q + 1) * K], p1b[q * K:(q + 1) * K]
    r0, r1 = ref_row(q)
    okA, okB = (a0 == r0 and a1 == r1), (b0 == r0 and b1 == r1)
    if okA and okB:
        continue
    bad += 1
    if bad <= 6:
        print('q=%d  A对=%s B对=%s   (qx,qy)=(%g,%g)  ref命中=%d'
              % (q, okA, okB, float(hy[q, 0]), float(hy[q, 1]),
                 sum(1 for v in r1 if v >= 0)))
        print('   ref j:', r1[:24])
        print('   A   j:', a1[:24], ' A qi:', a0[:8])
        print('   B   j:', b1[:24], ' B qi:', b0[:8])
        got = set(v for v in b1 if v >= 0)
        want = set(v for v in r1 if v >= 0)
        print('   B 少:', sorted(want - got)[:12], ' B 多/错:', sorted(got - want)[:12])
print('')
print('A 反例行数 = %d / %d ；B 反例行数见上一行口径' % (bad, M))
