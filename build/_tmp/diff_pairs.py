# -*- coding: utf-8 -*-
"""Read-only pairwise unified diff of op_kernel + op_host radius.cpp."""
import difflib, io, os, sys

ROOT = r'D:\cann_gcc_2026_mfg\ops\radius'

def rd(pkg, rel):
    p = os.path.join(ROOT, pkg, rel)
    if not os.path.isfile(p):
        return None
    return io.open(p, 'r', encoding='utf-8', errors='replace').read().split('\n')

def diff(a, b, files=('op_kernel/radius.cpp', 'op_host/radius.cpp')):
    print('=' * 78)
    print('A =', a, '  B =', b)
    for rel in files:
        ta, tb = rd(a, rel), rd(b, rel)
        if ta is None or tb is None:
            print('  %-24s missing' % rel); continue
        if ta == tb:
            print('  %-24s IDENTICAL (%d lines)' % (rel, len(ta))); continue
        d = list(difflib.unified_diff(ta, tb, fromfile=a + '/' + rel,
                                      tofile=b + '/' + rel, lineterm='', n=1))
        print('  %-24s %d diff lines' % (rel, len(d)))
        for ln in d:
            print('   ' + ln)
    # also compare the other two upload files
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        ta, tb = rd(a, rel), rd(b, rel)
        same = (ta == tb) if (ta is not None and tb is not None) else None
        print('  %-24s %s' % (rel, 'IDENTICAL' if same else ('DIFFERS' if same is False else 'missing')))

pairs = [
    ('v218-wrapscan', 'v219-wraplocal'),
    ('v115-suffixlocal', 'v198-localj'),
    ('v115-suffixlocal', 'v116-suffixlocalj'),
    ('v202-faithful', 'v202-localj'),
    ('v205-row1local', 'v202-faithful'),
    ('v125-closedglobal', 'v134-closedlocal'),
]
for a, b in pairs:
    diff(a, b)
