# -*- coding: utf-8 -*-
"""诊断：为什么 m=2047 不进 cells 臂、m=2048 进。直接看驱动 stderr 的 STAT/GATE 行。"""
import importlib.util
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUTD = os.path.join(HERE, '_win')
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_why_%d.txt' % os.getpid())

for name, n, m in (('win-m2048-d2-k8', 40960, 2048), ('win-m2047-d2-k8', 40960, 2047),
                   ('win-m4096-d2-k8', 40960, 4096), ('good-m6144-k8', 16384, 6144)):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, cs = ab.case_of(name, n, m, 2, 8, 6.0, ign=False, dtype='f32', seed=seed,
                         same=False, half=400)
    o = os.path.join(OUTD, 'why.%s.txt' % name)
    r, err = ab.run(os.path.join(OUTD, '_A.exe'), cs, o, 1)
    print('== %s (m=%d) returncode=%s len=%s' % (name, m, 'ok' if r is not None else 'FAIL',
                                                 len(r) if r else None))
    for ln in (err or '').split('\n'):
        if ln.strip():
            print('   |', ln.strip()[:200])
