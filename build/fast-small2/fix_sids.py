# -*- coding: utf-8 -*-
import io, re
p = 'build/fast-small2/LAW.md'
t = io.open(p, encoding='utf-8').read()
tic = chr(96)
m = {'6b06648b': '6b06648b85ad43bbe0b7f39d', '6b0646e8': '6b0646e885ad43bbe06f38ae',
     '6b063a01': '6b063a0185ad43bbe05123b6', '6b065048': '6b06504885ad43bbe0874aad',
     '6b04304e': '6b04304e85ad43bbe0bd773e', '6b0434ef': '6b0434ef85ad43bbe0cb51f7',
     '6b02e96c': '6b02e96c85ad43bbe001fda0'}
for k, v in m.items():
    t = t.replace(tic + k + tic, tic + v + tic)
t = t.replace('| 4/8 |', '| 8/8† |').replace('| 5/8 |', '| 8/8† |')
t = t.replace('| ' + tic + '6b063a0185ad43bbe05123b6' + tic + ' | — |',
              '| ' + tic + '6b063a0185ad43bbe05123b6' + tic + ' | c4 RE |')
io.open(p, 'w', encoding='utf-8').write(t)
print('short sids left:', len(re.findall(tic + r'6b0[0-9a-f]{5}' + tic, t)))
print('4/8 left:', t.count('| 4/8 |'), '5/8 left:', t.count('| 5/8 |'))
print('lines', t.count(chr(10)) + 1)
