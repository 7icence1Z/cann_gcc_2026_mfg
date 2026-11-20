# -*- coding: utf-8 -*-
"""Structural outline of every dumped doc: headings, code-fence ranges.
Writes UTF-8 itself (console is GBK)."""
import io, os, re

DUMP = os.path.join('build', 'refsdeep', 'dump')
OUTF = os.path.join('build', 'refsdeep', '_outline.txt')
FILES = ['L3963_radius_task_doc.md', 'L4585_KuaaMU_design.md', 'L4586_gcw_design.md',
         'L4587_ty1202_design.md', 'L4588_zhouzirui_design.md']

out = []
for fn in FILES:
    p = os.path.join(DUMP, fn)
    text = io.open(p, 'r', encoding='utf-8', newline='').read()
    L = text.split('\n')
    if L and L[-1] == '':
        L = L[:-1]
    out.append('=' * 100)
    out.append('%s   (%d lines)' % (fn, len(L)))
    out.append('=' * 100)
    fences = [(i + 1, s.strip()) for i, s in enumerate(L) if s.lstrip().startswith('```')]
    out.append('-- code fences (%d openers/closers) --' % len(fences))
    for idx in range(0, len(fences) - 1, 2):
        a, tag = fences[idx]
        b = fences[idx + 1][0]
        out.append('   fence %4d-%-4d  tag=%r  (%d lines)' % (a, b, tag, b - a - 1))
    if len(fences) % 2:
        out.append('   !! UNBALANCED fences, last at %r' % (fences[-1],))
    out.append('-- headings --')
    for i, s in enumerate(L):
        if re.match(r'^#{1,4}\s', s):
            out.append('   %4d| %s' % (i + 1, s.rstrip()[:110]))
    out.append('')

with io.open(OUTF, 'w', encoding='utf-8', newline='\n') as g:
    g.write('\n'.join(out))
print('wrote', OUTF, len(out), 'lines')
