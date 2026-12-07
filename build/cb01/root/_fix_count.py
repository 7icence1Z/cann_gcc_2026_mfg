# -*- coding: utf-8 -*-
import io
P = 'build/cb01/root/_whynot15.py'
s = io.open(P, encoding='utf-8', newline='').read()
old = '**三条同时成立的事实，合起来就是答案：**'
new = '**四条同时成立的事实，合起来就是答案：**'
n = s.count(old)
assert n == 1, n
io.open(P, 'w', encoding='utf-8', newline='').write(s.replace(old, new))
print('EXIT=0 replaced', n)
