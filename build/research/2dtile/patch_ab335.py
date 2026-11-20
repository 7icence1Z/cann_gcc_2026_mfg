# -*- coding: utf-8 -*-
"""给 ab2dt.py 加一列 2 = v335（新臂），并把比较臂从硬编码 1 改成 AB_NEW 环境变量。"""
import io
import sys

sys.stdout.reconfigure(errors='replace')
P = 'build/research/2dtile/ab2dt.py'
s = io.open(P, encoding='utf-8').read()

PAIRS = [
    ("    3: os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3', 'op_kernel', 'radius.cpp'),",
     "    3: os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3', 'op_kernel', 'radius.cpp'),\n"
     "    2: os.path.join(ROOT, 'ops', 'radius', 'v335-bigchunk-fp32', 'op_kernel', 'radius.cpp'),  # [v335] 新臂"),
    ("VECCOL = {0: False, 1: True, 3: True}",
     "VECCOL = {0: False, 1: True, 2: True, 3: True}"),
    ("    ex_b, ex_n, ex_o = exe_for(0), exe_for(1), exe_for(3)",
     "    NEW = int(os.environ.get('AB_NEW', '1'))   # [v335] AB_NEW=2 => 跑 v335\n"
     "    ex_b, ex_n, ex_o = exe_for(0), exe_for(NEW), exe_for(3)"),
    ("            ex = exe_for(1, land, ga, gb)",
     "            ex = exe_for(NEW, land, ga, gb)"),
]
for o, n in PAIRS:
    c = s.count(o)
    if c != 1:
        raise RuntimeError('命中 %d 次: %r' % (c, o[:50]))
    s = s.replace(o, n, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ab2dt.py  crlf=%d' % io.open(P, 'rb').read().count(b'\r\n'))
