# -*- coding: utf-8 -*-
"""m 扫描 × 三列（A=父包 B=新包 G=臂内无条件毒化）：
判据 A==G 为假 ⇒ `RadiusCellGroup` 前导真的执行了（臂进了 + 格非空）。
同一 seed ⇒ 数据形态固定，m 是唯一变量。"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUTD = os.path.join(HERE, '_win')
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_sweep2_%d.txt' % os.getpid())

EXE = {t: os.path.join(OUTD, '_%s.exe' % t) for t in ('A', 'B', 'G')}
n, k, r = 40960, 8, 6.0
print('%-7s %-9s %-8s %-9s %-9s %-6s %s' % ('m', 'armWorth', '门', 'A==B', 'A==G', '臂跑', '解析 快/回退'))
for m in (2048, 2049, 2560, 3072, 4096, 5120, 6144, 8192):
    worth = n * (0.156 - 6.0 / 128.0) - 1400.0 - n * 128.0 / m
    _nm, cs = ab.case_of('sweep-m%d' % m, n, m, 2, k, r, ign=False, dtype='f32', seed=11,
                         same=False, half=400)
    o = {}
    for t in ('A', 'B', 'G'):
        o[t], _e = ab.run(EXE[t], cs, os.path.join(OUTD, 'sw2.m%d.%s.txt' % (m, t)), 1)
    if None in o.values():
        print('%-7d %+9.0f RUN-FAIL' % (m, worth))
        continue
    on = (m <= 2048)
    # 快路查询数：每个非空格的第一段 min(512,size) 条走快路；m<=2048 且每格 <=512 行 ⇒ 全部
    fast = m if on else 0
    print('%-7d %+9.0f %-8s %-9s %-9s %-6s %d/%d'
          % (m, worth, 'ON' if on else 'OFF', o['A'] == o['B'], o['A'] == o['G'],
             o['A'] != o['G'], fast, m - fast))
