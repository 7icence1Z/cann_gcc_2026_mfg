# -*- coding: utf-8 -*-
"""单例诊断：打印 CORE 行，定位 `RadiusC6Ub2DGrid` 被哪道闸挡掉。"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import importlib.util as iu

spec = iu.spec_from_file_location('v', os.path.join(os.path.dirname(HERE), 'v2147_verify.py'))
v = iu.module_from_spec(spec)
spec.loader.exec_module(v)
ab = v.ab

n, m, k, r = 8192, 21846, 5, 0.1
if len(sys.argv) > 1:
    n, m, k, r = (int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]))
c = v.mk('dbg', n, m, 2, k, r, half=400)
out = os.path.join(v.OUTD, 'dbg.txt')
raw, err = ab.run(os.path.join(v.OUTD, '_B.exe'), c, out, 40)
print('raw', None if raw is None else len(raw))
ls = [l for l in err.split('\n') if l.startswith('CORE ')]
print('cores', len(ls))
for l in ls[:6] + ls[-3:]:
    print(' ', l)
