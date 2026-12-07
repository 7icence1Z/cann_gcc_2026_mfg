# -*- coding: utf-8 -*-
import io, sys
sys.argv = ['x', 'dbg', '4']
src = io.open('build/cb01/stacker/mkstack.py', encoding='utf-8').read()
src = src.replace('\nmain()\n', '\n')
g = {'__name__': 'dbg'}
exec(compile(src, 'mkstack.py', 'exec'), g)
Doc, ORDER = g['Doc'], g['ORDER']
D = g['D']
doc = Doc(io.open(g['BASE'], encoding='utf-8', newline='').read())
for nm, fn in ORDER[:4]:
    fn(doc)
pairs = g['changed_pairs'](D['gmask'][0])
out = io.open('build/cb01/stacker/dbg_h1.txt', 'w', encoding='utf-8', newline='\n')
out.write('pairs=%d\n' % len(pairs))
for a, b in pairs:
    out.write('OLD %r\nNEW %r\n' % (a[:90], b[:90]))
h = D['hoist940'][1]
out.write('\n--- h1 old side (%d lines), in-doc flags:\n' % len(h['old']))
for l in h['old']:
    out.write('%d\t%r\n' % (doc.t.count(l), l[:100]))
out.write('\n--- h1 new side extras:\n')
for l in h['new']:
    if doc.t.count(l) == 0:
        out.write('MISSING\t%r\n' % l[:100])
out.close()
print('ok')
