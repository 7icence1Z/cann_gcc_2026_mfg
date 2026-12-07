# -*- coding: utf-8 -*-
"""[v2278] 修 #6：`kDir` 跳 Stage 6 时**必须保留 syncAll #6**（out0 要写 gO0，而 S5 期间那里还是 gSX/gSY/gSJ）。
在 v2278_patch.py 之后跑：python -B build\v2278_patch.py && python -B build\v2278_fix6.py"""
import io
import sys

KER = r'ops\radius\v2278-c6-rowdirect\op_kernel\radius.cpp'
src = io.open(KER, encoding='utf-8', newline='').read()

A = ('        PipeBarrier<PIPE_ALL>();\n'
     '        syncAll();                       // #6（kW 专属；门是 tiling 标量 ⇒ 40 核一致）\n'
     '    }\n')
B = ('        PipeBarrier<PIPE_ALL>();\n'
     '        syncAll();                       // #6（kW 专属；门是 tiling 标量 ⇒ 40 核一致）\n'
     '    }\n'
     '    if (kW && kDir) { syncAll(); }        // [v2278] kDir 同样要 #6：out0 写 gO0 会踩 S5 正在读的 gSX/gSY/gSJ\n')

n = src.count(A)
print('anchor', n)
if n != 1:
    sys.exit(1)
src = src.replace(A, B)
io.open(KER, 'w', encoding='utf-8', newline='\n').write(src)
print('FIX6 OK bytes=%d lines=%d' % (len(src.encode('utf-8')), src.count('\n') + 1))
