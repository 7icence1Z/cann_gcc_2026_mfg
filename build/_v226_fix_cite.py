# -*- coding: utf-8 -*-
import io
import os

os.chdir(r'D:\cann_gcc_2026_mfg')
p = 'ops/radius/v226-pxbatch/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
subs = [
    ('哨兵是**编译进 exe 的**，不是我另加的：`tools/radius_hostsim.py:317-318`',
     '哨兵是**编译进 exe 的**，不是我另加的：`tools/radius_hostsim.py:317-319`'),
    ('检查在 `:351-356`，命中就打印', '检查在 `:351-353`，命中就打印'),
]
for a, b in subs:
    assert t.count(a) == 1, (a, t.count(a))
    t = t.replace(a, b)
d = t.encode('utf-8')
assert b'\r\n' not in d
assert not [c for c in d if c < 0x20 and c not in (0x0a, 0x09)]
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('OK  %d B / %d 行' % (len(d), t.count('\n')))
