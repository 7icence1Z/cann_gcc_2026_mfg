# -*- coding: utf-8 -*-
"""[v224] 用 subprocess 跑 cell_diff，把 stdout 写成 LF-only UTF-8 日志
（PowerShell 的 > 会产出 UTF-16，不能当原文引用）。"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'build', '_v224_02_cell_diff.log')
cmd = [sys.executable, 'tools/cell_diff.py',
       '--kernel', 'ops/radius/v224-wrapequal/op_kernel/radius.cpp',
       '--strict-on-implemented', '--verbose']
env = dict(os.environ)
env['PYTHONIOENCODING'] = 'utf-8'
p = subprocess.run(cmd, capture_output=True, cwd=ROOT, env=env)
out = p.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')
text = out.rstrip('\n') + '\n'
with io.open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
    fh.write(text)
print(text)
print('rc =', p.returncode)
if p.stderr.strip():
    print('stderr:', p.stderr.decode('utf-8', 'replace')[:800])
print('WROTE', OUT, len(text.encode('utf-8')), 'bytes, CRLF =', text.count('\r\n'))
