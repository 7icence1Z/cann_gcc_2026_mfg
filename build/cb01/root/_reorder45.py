# -*- coding: utf-8 -*-
"""把 _whynot15.py 里 4.6/4.7/4.8 三块搬到 4.5 之后，并修两处措辞。"""
import io, sys

P = 'build/cb01/root/_whynot15.py'
src = io.open(P, encoding='utf-8', newline='').read()
lines = src.split('\n')

# 1-based line numbers from the grep
i46 = 466 - 1      # '### 4.6'
i45 = 532 - 1      # '### 4.5'

# block A = [i46, i45)  ; block B = [i45, end-of-4.5)
# find end of 4.5 block: next line that is a section heading at any level after i45
end = None
for k in range(i45 + 1, len(lines)):
    s = lines[k].strip()
    if s.startswith('A("## ') or s.startswith('A("### ') or s.startswith('A("---'):
        end = k
        break
assert end is not None, 'end not found'

blkA = lines[i46:i45]
blkB = lines[i45:end]
rest = lines[end:]

# guard: block A must start with 4.6 and B with 4.5
assert '4.6' in blkA[0], blkA[0][:80]
assert '4.5' in blkB[0], blkB[0][:80]
assert any('4.8' in x for x in blkA), 'no 4.8 in A'

new = lines[:i46] + blkB + blkA + rest
out = '\n'.join(new)

# 2) 修正文里的 '+0.25 跨到 +1.2'
old_txt = '价钱从 `+0.25` 跨到 `+1.2`'
new_txt = '价钱从 `+0.25` 跨到 `+1.71`'
assert out.count(old_txt) == 1, out.count(old_txt)
out = out.replace(old_txt, new_txt)

# 3) 给"完全摊平"那行加幻想上限标记
old_row = '| **`F` 完全摊平**（`T` 足够大） |'
new_row = '| **`F` 完全摊平**（`T` 足够大，**幻想上限，做不到**） |'
assert out.count(old_row) == 1, out.count(old_row)
out = out.replace(old_row, new_row)

io.open(P, 'w', encoding='utf-8', newline='').write(out)

# verify heading order
order = [l.strip() for l in out.split('\n') if l.strip().startswith('A("### 4.')]
print('EXIT=0')
for o in order:
    print('  ', o[:46])
