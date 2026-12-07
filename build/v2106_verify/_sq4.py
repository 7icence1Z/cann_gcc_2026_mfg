# -*- coding: utf-8 -*-
import io
BT = chr(96)
p = 'ops/radius/v2106-csr-runmerge-firstk/NOTES.md'
t = io.open(p, encoding='utf-8').read()
old = "'python -X utf8 -B build/_prefire_check.py ops/radius/v2106-csr-runmerge-firstk --parent=ops/radius/v2104-combo-c3c6-csr'"
new = BT + old[1:-1] + BT
assert old in t
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('quotes left =', t.count("'"), 'bytes =', len(t.encode('utf-8')))
