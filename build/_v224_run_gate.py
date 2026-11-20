# -*- coding: utf-8 -*-
"""[v224] 用 subprocess 跑门禁并把 stdout 原样写成 LF-only UTF-8 日志
（PowerShell 的 > / Select 会把编码换成 UTF-16 或加 CRLF，不能直接当原文用）。"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'build', '_v224_03_gate.log')
cmd = [sys.executable, 'tools/pre_submit.py', 'ops/radius/v224-wrapequal',
       '--base', 'ops/radius/v218-wrapscan']
env = dict(os.environ)
env['PYTHONIOENCODING'] = 'utf-8'
p = subprocess.run(cmd, capture_output=True, cwd=ROOT, env=env)
out = p.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')
err = p.stderr.decode('utf-8', 'replace').replace('\r\n', '\n')
text = out.rstrip('\n') + '\n'
with io.open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
    fh.write(text)
if err.strip():
    with io.open(os.path.join(ROOT, 'build', '_v224_03_gate_stderr.log'), 'w',
                 encoding='utf-8', newline='\n') as fh:
        fh.write(err)
print(text)
print('rc =', p.returncode)
print('stderr 行数 =', len(err.split('\n')) - 1)
print('WROTE', OUT, len(text.encode('utf-8')), 'bytes, CRLF =', text.count('\r\n'))
