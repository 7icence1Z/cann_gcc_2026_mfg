# -*- coding: utf-8 -*-
"""变异测试：证明 `TQ >= 2` 的打包分支持真被执行过。

M1 把 `u.dist[(q-q0)*alP]` 换成 `u.dist[0]`：
  · `TQ == 1` ⇒ `q0 == q` ⇒ `(q-q0)*alP == 0` ⇒ **与正确版逐字节相同**
  · `TQ >= 2` ⇒ 组内所有查询共用 q0 的距离 ⇒ **必然算错**
⇒ 若有任何用例变红，说明打包分支在该用例里真跑了。
"""
import io, subprocess, sys, hashlib

K = 'ops/radius/v1610-exactq4/op_kernel/radius.cpp'
GOOD = '92610FFCAD3398B16154AF895A904DE4'
MUT = 'u.dist[(q-q0)*alP]'

h = hashlib.md5(io.open(K, 'rb').read()).hexdigest().upper()
assert h == GOOD, '当前文件不是正确版：%s' % h
t = io.open(K, encoding='utf-8', newline='').read()
assert t.count(MUT) == 1

io.open(K, 'w', encoding='utf-8', newline='\n').write(t.replace(MUT, 'u.dist[0]'))
print('>>> 已注入变异，跑 suite ...')
r = subprocess.run([sys.executable, '-X', 'utf8', '-B', 'build/_suite_vec.py', 'v1610-exactq4'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
out = r.stdout or ''
bad = [l.strip() for l in out.split('\n') if 'A==B: False' in l]
tail = [l.strip() for l in out.split('\n') if l.startswith('RESULT')]
print('\n'.join(tail))
print('变红的用例 %d 个：' % len(bad))
for l in bad:
    print('  ' + l)

io.open(K, 'w', encoding='utf-8', newline='\n').write(t)
h2 = hashlib.md5(io.open(K, 'rb').read()).hexdigest().upper()
print('>>> 已还原 md5=%s  %s' % (h2, 'OK' if h2 == GOOD else '!!! 不一致'))
if not bad:
    print('\n⛔ 打包分支一次都没被执行 ⇒ 本包价值 = 0（`v1290-qtile8` 的同一死法）')
