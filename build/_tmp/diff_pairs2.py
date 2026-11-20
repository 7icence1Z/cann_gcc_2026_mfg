# -*- coding: utf-8 -*-
"""Read-only pairwise unified diff of op_kernel + op_host radius.cpp (round 2)."""
import difflib, io, os

ROOT = r'D:\cann_gcc_2026_mfg\ops\radius'

def rd(pkg, rel):
    p = os.path.join(ROOT, pkg, rel)
    if not os.path.isfile(p):
        return None
    return io.open(p, 'r', encoding='utf-8', errors='replace').read().split('\n')

def diff(a, b, nctx=1):
    print('=' * 78)
    print('A =', a, '  B =', b)
    for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        ta, tb = rd(a, rel), rd(b, rel)
        if ta is None or tb is None:
            print('  %-26s missing' % rel); continue
        if ta == tb:
            print('  %-26s IDENTICAL (%d lines)' % (rel, len(ta))); continue
        d = list(difflib.unified_diff(ta, tb, fromfile=a + '/' + rel,
                                      tofile=b + '/' + rel, lineterm='', n=nctx))
        print('  %-26s %d diff lines' % (rel, len(d)))
        for ln in d:
            print('   ' + ln)

for a, b in [('v169-fullscan', 'v191-localj'), ('v115-suffixlocal', 'v191-localj'),
             ('v219-wraplocal', 'v250-tinycore'), ('v219-wraplocal', 'v249-localone'),
             ('v218-wrapscan', 'v250-tinycore')]:
    diff(a, b)
