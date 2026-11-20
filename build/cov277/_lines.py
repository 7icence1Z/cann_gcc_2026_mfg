# -*- coding: utf-8 -*-
import io

t = io.open('AGENTS.md', encoding='utf-8', newline='').read()
out = []
for ch in ('\u2464', '\u2465', '\u2466', '\u2467', '\u2468'):
    i = t.find(ch)
    if i < 0:
        out.append('%s NOT FOUND' % ch)
        continue
    line = t[t.rfind('\n', 0, i) + 1: t.index('\n', i)]
    out.append('%s  %d B :: %s' % (ch, len(line.encode('utf-8')), line))
io.open('build/cov277/_lines.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('written')
