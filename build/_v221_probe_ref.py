# -*- coding: utf-8 -*-
# 只读探查 tools/radius_ref.py 里 scanidx / wrap 格的定义（不修改该文件）
import io
import re

p = 'tools/radius_ref.py'
t = io.open(p, encoding='utf-8').read()
print('LEN', len(t), 'LINES', t.count('\n') + 1)
for m in re.finditer(r'scanidx', t):
    s = max(0, t.rfind('\n', 0, max(0, m.start() - 1500)))
    e = t.find('\n', m.end() + 900)
    ln = t.count('\n', 0, m.start()) + 1
    print('=== scanidx hit at line %d (chars %d) ===' % (ln, m.start()))
    print(t[s:e])
    print()
