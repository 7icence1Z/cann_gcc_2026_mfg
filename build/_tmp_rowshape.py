# -*- coding: utf-8 -*-
"""临时：用已编好的 c4ilv exe 重跑指定 m，统计输出行形态（0 命中行 / 满 K 行）。"""
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import numpy as np  # noqa: E402
import run_suite as RS  # noqa: E402

ab = RS.ab
exe = os.path.join(RS.OUTD, '_c4ilv_%s.exe' % (sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'))
N = int(sys.argv[3]) if len(sys.argv) > 3 else 24576

for m in [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else '1280').split(',')]:
    nm = 'c4-n%d-m%d' % (N, m)
    c = ab.case_of(nm, N, m, 2, 64, 6.0, ign=False, dtype='f32',
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    raw, err = ab.run(exe, c, '', 40)
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'GATE ', 'SORT ', 'ILV '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        d[kv[0]] = int(kv[1])
    t = raw.split()
    E = int(t[0])
    m2 = E // 64
    a = np.array([int(x) for x in t[1:]], dtype=np.int64).reshape(2, E)
    idx = a[0].reshape(m2, 64)
    cnt = (idx != -1).sum(axis=1)
    print('m=%-6d E=%d  行=%d  全-1行=%d  满64行=%d  cnt均值=%.2f  max=%d  min=%d'
          % (m, E, m2, int((cnt == 0).sum()), int((cnt == 64).sum()), cnt.mean(), cnt.max(), cnt.min()))
    print('   csrok=%s csrno=%s poolg=%s spok=%s qsarm=%s calib=%s spcal=%s cell=%s qn=%s full=%s'
          % (d.get('csrok'), d.get('csrno'), d.get('poolg'), d.get('spok'), d.get('qsarm'),
             d.get('calib'), d.get('spcal'), d.get('cell'), d.get('qn'), d.get('full')))
    print('   golden 全-1 行（若实现 == 判据）应 ≈ 上面第二列')
    g = ab.REF.golden(c, RS.cell_name(c))
    gi = g[0].reshape(m2, 64)
    gc = (gi != -1).sum(axis=1)
    print('   GOLD 全-1行=%d 满64行=%d cnt均值=%.2f  与实际全-1行 %d 一致=%s'
          % (int((gc == 0).sum()), int((gc == 64).sum()), gc.mean(),
             int((cnt == 0).sum()), bool(((cnt == 0) == (gc == 0)).all())))
