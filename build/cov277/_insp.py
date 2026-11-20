# -*- coding: utf-8 -*-
import io

t = io.open('AGENTS.md', encoding='utf-8', newline='').read()
print('total bytes', len(t.encode('utf-8')))
i = t.index('(7)'.replace('(7)', '\u2466'))          # ⑦
j = t.index('\u2468')                                 # ⑨
seg = t[i:j]
print('--- bytes of ⑦ paragraph (before ⑨):', len(seg.encode('utf-8')))
for ln in seg.split('\n'):
    print('%5d | %s' % (len(ln.encode('utf-8')), ln[:150]))
print('--- ⑨ line bytes:', len(t[j:t.index('\n', j)].encode('utf-8')))
