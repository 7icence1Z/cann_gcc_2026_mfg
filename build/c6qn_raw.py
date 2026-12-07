# -*- coding: utf-8 -*-
"""把 c6qn_probe 的**原始计数器输出**（@@P / @@TOT）落盘，供报告逐字引用。

复用 `build/c6qn_out/_v2332-c6qn-dedup.exe`（不重编译），只跑一条用例。
用例参数与 build/c6qn_probe.py 里的 `c6_k17_n8192_m24576` 逐字相同（同 seed）。
"""
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
OUT = os.path.join(ROOT, 'build', 'c6qn_out')
EXE = os.path.join(OUT, '_v2332-c6qn-dedup.exe')
NAME, N, M, K, R = 'c6_k17_n8192_m24576', 8192, 24576, 17, 0.126

ab.CASE = os.path.join(OUT, '_case_%d.txt' % os.getpid())
c = ab.case_of(NAME, N, M, 2, K, R, ign=False, dtype='f32',
               seed=(zlib.crc32(NAME.encode('utf-8')) & 0xFFFF) + 11,
               nohit=False, same=False, bx=1, by=1, half=400)[1]
raw, err = ab.run(EXE, c, os.path.join(OUT, 'x_%s.txt' % NAME), 40, 0, 0, 0)
with io.open(os.path.join(OUT, 'raw_%s.log' % NAME), 'w', encoding='utf-8', newline='\n') as f:
    f.write(err + '\n')
print('gold =', RS.cmp_gold(raw, c)[0])
print('raw lines ->', os.path.join('build', 'c6qn_out', 'raw_%s.log' % NAME))
