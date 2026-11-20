# -*- coding: utf-8 -*-
"""抓 v218 -> v243 的 kernel 逐行 diff 到 build/_v243_io/kernel.diff（UTF-8, LF）。"""
import io
import subprocess
import sys

OUT = 'build/_v243_io/kernel.diff'
A = 'ops/radius/v218-wrapscan/op_kernel/radius.cpp'
B = 'ops/radius/v243-distidx-full/op_kernel/radius.cpp'
p = subprocess.run(['git', 'diff', '--no-index', '--unified=1', '--', A, B],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
txt = p.stdout.replace(A, 'v218/op_kernel/radius.cpp').replace(B, 'v243/op_kernel/radius.cpp')
txt = txt.replace('\r\n', '\n')
io.open(OUT, 'w', encoding='utf-8', newline='\n').write(txt)
print('rc=%d  bytes=%d  CRLF=%d  lines=%d'
      % (p.returncode, len(txt), txt.count('\r'), txt.count('\n')))
for line in txt.split('\n'):
    if line.startswith('@@'):
        print(line)
