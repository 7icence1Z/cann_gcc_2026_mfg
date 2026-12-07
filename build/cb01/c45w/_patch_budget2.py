# -*- coding: utf-8 -*-
p = 'build/cb01/c45w/C45BUDGET.md'
t = open(p, encoding='utf-8').read()
a = '**`E` 的向量部分 = 438 cyc/查询**\uff0c只有'
b = '**`E` 的向量部分 = 511 cyc/查询**\uff0c只有'
assert t.count(a) == 1, t.count(a)
t = t.replace(a, b)
assert '438' not in t, [l for l in t.split('\n') if '438' in l]
open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok', len(t.encode()), 'ctrl', [c for c in t if ord(c) < 0x20 and c not in '\n\t'], 'CRLF', t.count('\r'))
