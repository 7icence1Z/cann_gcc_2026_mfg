# -*- coding: utf-8 -*-
"""Extract every fenced code block with original doc line numbers -> _codeblocks.txt."""
import io, os

DUMP = os.path.join('build', 'refsdeep', 'dump')
OUTF = os.path.join('build', 'refsdeep', '_codeblocks.txt')
FILES = ['L4585_KuaaMU_design.md', 'L4586_gcw_design.md', 'L4587_ty1202_design.md',
         'L4588_zhouzirui_design.md']

out = []
for fn in FILES:
    text = io.open(os.path.join(DUMP, fn), 'r', encoding='utf-8', newline='').read()
    L = text.split('\n')
    if L and L[-1] == '':
        L = L[:-1]
    out.append('#' * 100)
    out.append('## FILE: %s   (%d lines)' % (fn, len(L)))
    out.append('#' * 100)
    i = 0
    n = 0
    while i < len(L):
        if L[i].lstrip().startswith('```'):
            start = i + 1
            tag = L[i].strip()
            j = i + 1
            while j < len(L) and not L[j].lstrip().startswith('```'):
                j += 1
            n += 1
            out.append('')
            out.append('--- block %d: doc lines %d-%d (fence %r) ---' % (n, start, j, tag))
            for k in range(start, min(j, len(L))):
                out.append('%4d| %s' % (k + 1, L[k]))
            i = j + 1
        else:
            i += 1
    out.append('')
    out.append('== %d blocks in %s ==' % (n, fn))
    out.append('')

with io.open(OUTF, 'w', encoding='utf-8', newline='\n') as g:
    g.write('\n'.join(out))
print('wrote', OUTF, 'lines=', len(out))
