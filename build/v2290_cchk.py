# -*- coding: utf-8 -*-
"""核对 `@@C` 候选表：cf[t] 是否真的等于 gx[hi2[t]/4]（x 平面 / y 平面各自）。
用法：python -B build\v2290_cchk.py
"""
import io
import importlib.util
import os
import re
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('ap', os.path.join(ROOT, 'build', 'v2290_armprobe.py'))
ap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ap)
ab = ap.ab

name = 'rejkw-m512'
case = ab.case_of(name, 8192, 512, 2, 12, 6.0, ign=False, dtype='f32',
                  seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                  nohit=False, same=False, bx=1, by=1, half=400)[1]
gx = case.x.reshape(-1, 2)
L = io.open(r'build\v2202_suite\_out\dbg_c6.log', encoding='utf-8', errors='replace').read().split('\n')
rows = {}
for l in L:
    if not l.startswith('@@C'):
        continue
    m = re.match(r'@@C b=(\d+) i=(\d+) j=(-?\d+) x=(-?[\d.]+) y=(-?[\d.]+)', l)
    if m:
        b, i, j, x, y = int(m.group(1)), int(m.group(2)), int(m.group(3)), float(m.group(4)), float(m.group(5))
        rows.setdefault(b, []).append((i, j, x, y))
for b in sorted(rows):
    r = rows[b]
    badx = bady = badoff = 0
    firstbad = []
    for (i, j, x, y) in r:
        if j < 0 or j >= 8192:
            badoff += 1
            if len(firstbad) < 3:
                firstbad.append(('off', i, j, x, y))
            continue
        if abs(x - float(gx[j][0])) > 1e-3:
            badx += 1
            if len(firstbad) < 3:
                firstbad.append(('x', i, j, x, float(gx[j][0])))
        if abs(y - float(gx[j][1])) > 1e-3:
            bady += 1
            if len(firstbad) < 3:
                firstbad.append(('y', i, j, y, float(gx[j][1])))
    jj = [t[1] for t in r]
    inc = all(jj[t] <= jj[t + 1] for t in range(len(jj) - 1))
    print('b=%d 条目=%d 越界=%d x不符=%d y不符=%d 递增=%s' % (b, len(r), badoff, badx, bady, inc))
    for f in firstbad:
        print('   ', f)
print('gx[392] =', gx[392], ' gx[7954] =', gx[7954])
