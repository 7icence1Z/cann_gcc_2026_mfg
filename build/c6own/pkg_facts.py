# -*- coding: utf-8 -*-
"""取 v2471-c6ydma 的包装盒硬事实（字节数 / CRLF / md5 / workspace 行），供 NOTES 引用。"""
import hashlib
import io
import os

R = r'D:\cann_gcc_2026_mfg'
base = os.path.join(R, 'ops', 'radius', 'v2335-us4-fma')
new = os.path.join(R, 'ops', 'radius', 'v2471-c6ydma')
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
print('%-34s %10s %10s %5s  %s' % ('file', 'bytes', 'base bytes', 'CRLF', 'md5'))
for rel in FILES:
    pn = os.path.join(new, rel)
    pb = os.path.join(base, rel)
    bn = open(pn, 'rb').read()
    bb = open(pb, 'rb').read()
    print('%-34s %10d %10d %5d  %s' % (rel, len(bn), len(bb), bn.count(b'\r\n'),
                                       hashlib.md5(bn).hexdigest()))
print()
print('base kernel md5 =',
      hashlib.md5(open(os.path.join(base, 'op_kernel/radius.cpp'), 'rb').read()).hexdigest())
print('notes 存在 =', os.path.exists(os.path.join(new, 'NOTES.md')))
print('workspace 行:')
for ln in io.open(os.path.join(new, 'op_host', 'radius.cpp'), encoding='utf-8'):
    if 'WorkspaceSizes' in ln:
        print('   ', ln.strip()[:110])
for rel in FILES:
    tot = 0
    for l in io.open(os.path.join(new, rel), 'rb'):
        tot += len(l)
    if tot >= 390000:
        print('!! 超 390 KB:', rel, tot)
print('4 文件总字节 =', sum(os.path.getsize(os.path.join(new, r)) for r in FILES))
print('最大单文件字节 =', max(os.path.getsize(os.path.join(new, r)) for r in FILES))
