# -*- coding: utf-8 -*-
"""在 cells 臂 fixture（bn=40）上做一次变异测试：证明 `TQ >= 2` 真跑了。

M1：`u.dist[(q-q0)*alP]` -> `u.dist[0]`。`TQ==1` 时逐字节等价，`TQ>=2` 时必错。
"""
import io, subprocess, sys, hashlib

K = 'ops/radius/v1610-exactq4/op_kernel/radius.cpp'
GOOD = '92610FFCAD3398B16154AF895A904DE4'
MUT = 'u.dist[(q-q0)*alP]'

h = hashlib.md5(io.open(K, 'rb').read()).hexdigest().upper()
assert h == GOOD
t = io.open(K, encoding='utf-8', newline='').read()
assert t.count(MUT) == 1
io.open(K, 'w', encoding='utf-8', newline='\n').write(t.replace(MUT, 'u.dist[0]'))
print('>>> M1 注入，跑 cells 臂 fixture bn=40 ...')
r = subprocess.run([sys.executable, '-X', 'utf8', '-B', 'build/v1032_pc.py',
                    'v1610-exactq4', '40'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
out = (r.stdout or '') + (r.stderr or '')
bad = [l.strip() for l in out.split('\n') if 'A==B: False' in l]
print('\n'.join(l.strip() for l in out.split('\n') if l.strip().startswith('RESULT')))
print('变红 %d 个：' % len(bad))
for l in bad:
    print('  ' + l)
io.open(K, 'w', encoding='utf-8', newline='\n').write(t)
h2 = hashlib.md5(io.open(K, 'rb').read()).hexdigest().upper()
print('>>> 还原 md5=%s  %s' % (h2, 'OK' if h2 == GOOD else '!!! 不一致'))
