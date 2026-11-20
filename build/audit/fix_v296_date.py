# -*- coding: utf-8 -*-
import io
p = 'ops/radius/v296-ptrxtail/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
assert t.count('2026-11-21') == 1
t = t.replace('2026-11-21', '2026-11-19')
assert t.count('2026-11-19') >= 1
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('date fixed; CR =', t.count('\r'))
