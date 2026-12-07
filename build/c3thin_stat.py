# -*- coding: utf-8 -*-
"""c3 真 shape 上父包 / 新包的操作计数对比（shim 计数，只是**语义/操作数**证据，不是时间）。

用途：兑现「唯一变量不额外收税」—— 逐项比 `STAT`（向量 op 数 / 标量读 / 标量写 / DMA 次数）。
用法: python -X utf8 -B build/c3thin_stat.py [child] [parent]
"""
import importlib.util
import os
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
_s = importlib.util.spec_from_file_location('p', os.path.join(HERE, 'c3thin_probe.py'))
sys.argv = ['x']          # 让被导入脚本的 argv 解析退到默认值
pr = importlib.util.module_from_spec(_s)
try:
    _s.loader.exec_module(pr)
except SystemExit:
    pass

ab = pr.ab
CHILD, PARENT = 'v2440-c3thin', 'v2335-us4-fma'

exC = pr.build(CHILD, 'B', True)
exP = pr.build(PARENT, 'A', False)

CASES = [
    ('c3-real', 17515, 346, 2, 64, 6.0, 'f16', 400),
    ('c3-m33', 4097, 33, 2, 64, 6.0, 'f16', 400),
]


def stats(err):
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            d[pre.strip() + '.' + kv[0]] = int(kv[1])
                        except ValueError:
                            pass
    return d


for (name, n, m, d, k, r, dt, half) in CASES:
    _, c = ab.case_of(name, n, m, d, k, r, dtype=dt, seed=5, half=half)
    for bn in (40,):
        rP, eP = ab.run(exP, c, os.path.join(pr.OUTD, 'statA.txt'), bn)
        rC, eC = ab.run(exC, c, os.path.join(pr.OUTD, 'statB.txt'), bn)
        sP, sC = stats(eP), stats(eC)
        print('== %s  bn=%d   A==B:%s' % (name, bn, rP == rC))
        keys = sorted(set(sP) | set(sC))
        for kk in keys:
            a, b = sP.get(kk, 0), sC.get(kk, 0)
            if a or b:
                print('   %-14s 父 %-10d 新 %-10d 差 %+d' % (kk, a, b, b - a))
