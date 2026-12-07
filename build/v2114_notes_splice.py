# -*- coding: utf-8 -*-
import io
P = 'D:/cann_gcc_2026_mfg/ops/radius/v2114-c6-csr-true/NOTES.md'
t = io.open(P, encoding='utf-8').read()
NL = chr(10)
for frag, anchor in (('build/v2114_frag1.md', '## 2. 本包改了什么'),
                     ('build/v2114_frag2.md', '## 7. 预期收益')):
    s = io.open('D:/cann_gcc_2026_mfg/' + frag, encoding='utf-8').read()
    if t.count(anchor) != 1:
        raise SystemExit('anchor %s -> %d' % (anchor, t.count(anchor)))
    t = t.replace(anchor, s + anchor)
io.open(P, 'w', encoding='utf-8', newline=NL).write(t)
print('ok chars=%d' % len(t))