# -*- coding: utf-8 -*-
import io
import sys
sys.stdout.reconfigure(encoding='utf-8')

p = r'build\_v379_pack.py'
t = io.open(p, encoding='utf-8', newline='').read()

# 槽内张量改名，避免遮蔽函数作用域的 qy0/qy1（查询 y 表）
for a, b in [('qx0', 'sx0'), ('qx1', 'sx1'), ('qix', 'six'),
             ('Duplicate(qy0', 'Duplicate(sy0'), ('Duplicate(qy1', 'Duplicate(sy1'),
             ('LocalTensor<float> qy0(', 'LocalTensor<float> sy0('),
             ('LocalTensor<float> qy1(', 'LocalTensor<float> sy1(')]:
    t = t.replace(a, b)

old = """                if (DD == 2 && nvu >= 1024u) {
                    Adds(tt, c0, -yy0, al);"""
new = """#if !NRC_GM_PLANE
                if (DD == 2 && nvu >= 1024u) {
                    Adds(tt, c0, -yy0, al);"""
assert t.count(old) == 1
t = t.replace(old, new)

old2 = """                    if (pnseg > 0u) { RP_FLUSH(); }
                }
"""
new2 = """                    if (pnseg > 0u) { RP_FLUSH(); }
                }
#endif
"""
assert t.count(old2) == 1
t = t.replace(old2, new2)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched script ok')
for line in t.split('\n'):
    if 'sy0' in line or 'sx0' in line or 'six' in line or 'NRC_GM_PLANE' in line or 'RP_FLUSH' in line:
        print('  ', line.strip()[:120])
