# -*- coding: utf-8 -*-
"""Read-only: v120 vs v115 diff; v251 probe nature; v198 NOTES check."""
import difflib, io, os, re

ROOT = r'D:\cann_gcc_2026_mfg\ops\radius'

def rd(pkg, rel):
    p = os.path.join(ROOT, pkg, rel)
    return io.open(p, 'r', encoding='utf-8', errors='replace').read().split('\n') if os.path.isfile(p) else None

for a, b in [('v115-suffixlocal', 'v120-yframej')]:
    print('=' * 70, '\nA =', a, ' B =', b)
    for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp'):
        ta, tb = rd(a, rel), rd(b, rel)
        if ta == tb:
            print('  %-24s IDENTICAL' % rel); continue
        d = list(difflib.unified_diff(ta, tb, fromfile=a, tofile=b, lineterm='', n=1))
        print('  %-24s %d diff lines' % (rel, len(d)))
        for ln in d: print('   ' + ln)

print('=' * 70)
t = io.open(os.path.join(ROOT, 'v251-probe0local', 'NOTES.md'), encoding='utf-8', errors='replace').read()
print('v251 NOTES head:\n' + '\n'.join(t.split('\n')[:18]))
print('=' * 70)
t = io.open(os.path.join(ROOT, 'v198-localj', 'NOTES.md'), encoding='utf-8', errors='replace').read()
print('v198 NOTES head:\n' + '\n'.join(t.split('\n')[:12]))
print('...v198 NOTES §5:\n' + '\n'.join([x for x in t.split('\n') if '5.' in x[:4] or '§5' in x][:8]))
