# -*- coding: utf-8 -*-
"""挑一个 `k=8` 形状：使 cells 臂在本机模拟器里**真的进得去**（`o0` 64 B 对齐是宿主分配产物）。

判据 = 本包相对父包 `GatherMask` 计数是否减少（减少量 = 被快路吃掉的查询数）。
"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_out')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(HERE, '_probe', '_c8_%d.txt' % os.getpid())
os.makedirs(os.path.join(HERE, '_probe'), exist_ok=True)

exB = os.path.join(OUTD, '_v1980-cells-pipesplit_B.exe')   # 新
ex0 = os.path.join(OUTD, '_v1977-cells-t2-d3_B0.exe')      # 父


def gmsk(err):
    for ln in (err or '').split('\n'):
        if ln.strip().startswith('ST3 '):
            d = {}
            for it in ln.split()[1:]:
                if '=' in it:
                    kk, v = it.split('=', 1)
                    d[kk] = int(v)
            return d.get('gmsk', -1)
    return -2


for (nm, n, m, k) in (('e', 20488, 6000, 8), ('f', 20480, 6008, 8),
                      ('g', 20488, 6008, 8), ('h', 24584, 6016, 8),
                      ('i', 16392, 6152, 8), ('j', 20480, 6000, 16)):
    _x, c = ab.case_of('k8probe-' + nm, n, m, 2, k, 6.0, seed=900 + n, half=400)
    r1, e1 = ab.run(exB, c, os.path.join(HERE, '_probe', 'k8_%s_new.txt' % nm), 40)
    r0, e0 = ab.run(ex0, c, os.path.join(HERE, '_probe', 'k8_%s_old.txt' % nm), 40)
    g1, g0 = gmsk(e1), gmsk(e0)
    print('n=%-6d m=%-5d k=%-3d  gmsk base=%-7d new=%-7d  Δ=%-7d  out同=%s'
          % (n, m, k, g0, g1, g1 - g0, r0 == r1))
