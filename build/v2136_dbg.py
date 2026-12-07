# -*- coding: utf-8 -*-
"""单用例逐槽对照：python -X utf8 -B build/v2136_dbg.py <case-name>
复用 v2136_verify.py 已编好的 A/B 可执行文件，把某个 seg 用例的 row0/row1 逐查询摊开。
"""
import importlib.util
import io
import os
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_v2136')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_dbg_case.txt')

NAME = sys.argv[1] if len(sys.argv) > 1 else 'S01-eq-b4-m20-k5-dense'
BN = int(sys.argv[2]) if len(sys.argv) > 2 else 1
CASES = {
    'S01-eq-b4-m20-k5-dense':  (320, 20, 5, 100.0, 4, [0, 80, 160, 240, 320], [0, 5, 10, 15, 20], 0, 0),
    'S06-empty-xb1-m20-k4':    (320, 20, 4, 100.0, 4, [0, 100, 100, 240, 320], [0, 5, 10, 15, 20], 0, 0),
    'S08-m20-k1-dense':        (256, 20, 1, 100.0, 4, [0, 128, 256], [0, 10, 20], 0, 0),
}
n, m, k, r, half, px, py, ign, same = CASES[NAME]
seed = (zlib.crc32(NAME.encode('utf-8')) & 0xFFFF) + 7
rng = np.random.default_rng(seed)
gx = ab.cloud(rng, n, 2, half)
gy = gx.copy() if same else ab.cloud(rng, m, 2, half)
c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=bool(ign), dtype='f32')

exA = os.path.join(OUTD, '_v2136_A.exe')
exB = os.path.join(OUTD, '_v2136_B.exe')
exM = os.path.join(OUTD, '_v2136_M.exe')
outs = {}
for tag, exe in (('A', exA), ('B', exB), ('M', exM)):
    if not os.path.isfile(exe):
        continue
    o = os.path.join(OUTD, '%s.dbg.%s.txt' % (NAME, tag))
    outs[tag], ee = ab.run(exe, c, o, BN, 0, 1, 0)
print('E = %d  (m=%d k=%d)  px=%s py=%s' % (m * k, m, k, px, py))
for tag in ('A', 'B', 'M'):
    if outs.get(tag) is not None:
        outs[tag] = [int(x) for x in outs[tag].split()][1:]   # 去掉首行 E
print('len A=%d len B=%d' % (len(outs['A']), len(outs['B'])))
fd = [t for t in range(min(len(outs['A']), len(outs['B']))) if outs['A'][t] != outs['B'][t]]
print('A==B:', outs['A'] == outs['B'], ' B==M:', outs.get('B') == outs.get('M'),
      ' ndiff=%d  first=%d' % (len(fd), fd[0] if fd else -1))
if fd:
    print('  first few diffs (idx: A B):', [(t, outs['A'][t], outs['B'][t]) for t in fd[:8]])
E = m * k
for i in range(m):
    seg_b = 0
    while (seg_b + 1) < (len(py) - 1) and py[seg_b + 1] <= i:
        seg_b += 1
    r0a = [outs['A'][i * k + t] for t in range(k)]
    r1a = [outs['A'][E + i * k + t] for t in range(k)]
    r0b = [outs['B'][i * k + t] for t in range(k)]
    r1b = [outs['B'][E + i * k + t] for t in range(k)]
    r1m = [outs['M'][E + i * k + t] for t in range(k)] if outs.get('M') else []
    mark = '' if (r0a == r0b and r1a == r1b) else '   <<< DIFF'
    print('q%-3d b=%d  A0=%s' % (i, seg_b, r0a))
    print('        A1=%s' % (r1a,))
    if mark:
        print('        B0=%s' % (r0b,))
        print('        B1=%s%s' % (r1b, mark))
        print('        M1=%s' % (r1m,))
