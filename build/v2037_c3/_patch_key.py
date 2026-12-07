# -*- coding: utf-8 -*-
"""一次性补丁：golden 缓存 key 加 r；退化网格期望。"""
import io

p = 'build/v2037_c3/test_v2037.py'
s = io.open(p, encoding='utf-8', newline='').read()
a = '        key = (n, m, k)'
b = '        key = (n, m, k, r)          # r 必须进 key：密度阶梯同 (n,m,k) 不同 r'
assert a in s, 'key 行没找到'
assert b not in s, '已打过'
s = s.replace(a, b)
a2 = '    if not (r > 0.0):\n        return 0'
b2 = ('    if not (r > 0.0):\n        return 0\n'
      '    if r >= 1.0:\n'
      '        return 0        # r >= span/2（本驱动 span≈2）⇒ gn<=2 退化网格 ⇒ #1b 后一致回退')
assert a2 in s, 'r>0 行没找到'
s = s.replace(a2, b2)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched; CRLF =', s.count('\r\n'))
