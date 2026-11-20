# -*- coding: utf-8 -*-
"""[v224] 生成 §2 用的 unified=0 原文补丁（LF-only、UTF-8），并统计 +/- 行数。"""
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'build', '_v224_05_diff_u0.patch')
A = 'ops/radius/v218-wrapscan/op_kernel/radius.cpp'
B = 'ops/radius/v224-wrapequal/op_kernel/radius.cpp'

p = subprocess.run(['git', '--no-pager', 'diff', '--no-index', '--unified=0', A, B],
                   capture_output=True, cwd=ROOT)
text = p.stdout.decode('utf-8').replace('\r\n', '\n')
with io.open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
    fh.write(text)
lines = text.split('\n')
add = [l for l in lines if l.startswith('+') and not l.startswith('+++')]
rem = [l for l in lines if l.startswith('-') and not l.startswith('---')]
hun = [l for l in lines if l.startswith('@@')]


def code(ls):
    out = []
    for l in ls:
        body = l[1:].strip()
        if body and not body.startswith('//'):
            out.append(body)
    return out


print('git rc =', p.returncode)
print('hunks  =', len(hun))
print('+ 行   =', len(add), ' 其中纯代码', len(code(add)))
print('- 行   =', len(rem), ' 其中纯代码', len(code(rem)))
print('CRLF   =', text.count('\r\n'))
print('WROTE', OUT)
