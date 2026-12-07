# -*- coding: utf-8 -*-
"""M0：29 用例到底走不走 cells 臂 `RadiusCellExact`？

变异点放在 `RadiusCellExact` **标量尾**里（与 TQ 无关，无条件执行）：
    a.o1[i*a.k+count] = id;   ->   a.o1[i*a.k+count] = id + 1;
只要 `RadiusCellExact` 被调用过一次且该查询有命中，输出必错。
若 29 用例仍全绿 ⇒ **`_suite_vec.py` 对 cells 臂零覆盖**。
"""
import io, subprocess, sys, hashlib

K = 'ops/radius/v1610-exactq4/op_kernel/radius.cpp'
GOOD = '92610FFCAD3398B16154AF895A904DE4'
MUT = '            a.o1[i*a.k+count] = id;'

h = hashlib.md5(io.open(K, 'rb').read()).hexdigest().upper()
assert h == GOOD
t = io.open(K, encoding='utf-8', newline='').read()
assert t.count(MUT) == 1, '锚点次数 %d' % t.count(MUT)
io.open(K, 'w', encoding='utf-8', newline='\n').write(
    t.replace(MUT, '            a.o1[i*a.k+count] = id + 1;'))
print('>>> M0 已注入（`RadiusCellExact` 标量尾无条件变异），跑 suite ...')
r = subprocess.run([sys.executable, '-X', 'utf8', '-B', 'build/_suite_vec.py', 'v1610-exactq4'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
out = r.stdout or ''
bad = [l.strip() for l in out.split('\n') if 'A==B: False' in l]
print('\n'.join(l.strip() for l in out.split('\n') if l.startswith('RESULT')))
print('变红 %d 个：' % len(bad))
for l in bad:
    print('  ' + l)
io.open(K, 'w', encoding='utf-8', newline='\n').write(t)
h2 = hashlib.md5(io.open(K, 'rb').read()).hexdigest().upper()
print('>>> 还原 md5=%s  %s' % (h2, 'OK' if h2 == GOOD else '!!! 不一致'))
if not bad:
    print('\n⛔ `_suite_vec.py` 29 用例完全不进 `RadiusCellExact` ⇒ 五门绿对 cells 臂零信息量。')
