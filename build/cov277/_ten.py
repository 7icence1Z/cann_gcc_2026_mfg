# -*- coding: utf-8 -*-
import io

t = io.open('AGENTS.md', encoding='utf-8', newline='').read()
ch = '\u2469'
i = -1
out = []
while True:
    i = t.find(ch, i + 1)
    if i < 0:
        break
    a = t.rfind('\n', 0, i) + 1
    b = t.index('\n', i)
    out.append('pos %d  line %d  :: %s' % (i, t.count('\n', 0, i) + 1, t[a:b][:220]))
io.open('build/cov277/_ten.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out) or 'none')
print('done', len(out))
