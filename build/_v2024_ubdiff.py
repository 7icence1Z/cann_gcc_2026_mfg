# -*- coding: utf-8 -*-
import difflib
a = open('build/v2024_audit/UbDirect_v2014.txt', encoding='utf-8').read().split('\n')
b = open('build/v2024_audit/UbDirect_v2019.txt', encoding='utf-8').read().split('\n')
out = []
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag != 'equal':
        out.append('### %s  old[%d:%d] new[%d:%d]' % (tag, i1 + 1, i2, j1 + 1, j2))
        for l in a[i1:i2]:
            out.append('  - ' + l)
        for l in b[j1:j2]:
            out.append('  + ' + l)
open('build/v2024_audit/ubdiff.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
print('blocks:', sum(1 for l in out if l.startswith('###')))
