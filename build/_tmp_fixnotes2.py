import io

p = 'ops/radius/v2145-c5-break/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
old = '| `Mul`（`as` 宽） | 13 602 368 | 12 867 200 | **−735 168** | −143.6 | 3×`Mul` × (as−al) |'
new = '| `Mul`（`as` 宽） | 14 337 536 | 13 602 368 | **−735 168** | −143.6 | 3×`Mul` × (as−al) |'
assert old in t, 'anchor miss'
t = t.replace(old, new, 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
vals = [14337536, 11357056, 8040336, 16868288, 2398440, 4669952, 4424896]
print('parent row sum =', sum(vals), '(should be 62096504)')
print('patched ok, bytes', len(t.encode('utf-8')))
