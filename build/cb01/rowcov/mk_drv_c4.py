# -*- coding: utf-8 -*-
"""从 drv_probe.cpp 生成 drv_c4.cpp（只把 rowcov_report 换成 c4_report）。"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
src = io.open(os.path.join(HERE, 'drv_probe.cpp'), encoding='utf-8').read()
a = 'static void rowcov_report(int bid);'
b = 'static void c4_report(int bid, int last);'
assert src.count(a) == 1
src = src.replace(a, b)
a2 = '        rowcov_report((int)bid);'
b2 = '        c4_report((int)bid, (bid + 1 == bn) ? 1 : 0);'
assert src.count(a2) == 1
src = src.replace(a2, b2)
src = src.replace('[2dtile 模拟器驱动]', '[c4 条数探针驱动]')
with io.open(os.path.join(HERE, 'drv_c4.cpp'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)
print('ok', len(src), 'bytes, CRLF =', src.count('\r\n'))
