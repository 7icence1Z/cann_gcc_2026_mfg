# -*- coding: utf-8 -*-
"""Read-only scan v2: any row1 write that SUBTRACTS anything (local-frame candidate)."""
import re, os, io

ROOT = r'D:\cann_gcc_2026_mfg\ops\radius'
wr = re.compile(r'(a\.)?o1\[[^\]]*\]\s*=\s*(.+?);')
hits = []
for d in sorted(os.listdir(ROOT)):
    f = os.path.join(ROOT, d, 'op_kernel', 'radius.cpp')
    if not os.path.isfile(f):
        continue
    for idx, ln in enumerate(io.open(f, encoding='utf-8', errors='replace').read().split('\n'), 1):
        m = wr.search(ln)
        if not m:
            continue
        rhs = m.group(2).strip()
        if re.fullmatch(r'-1|-2|-3', rhs):
            continue
        if '-' in rhs:
            hits.append((d, idx, rhs))
for d, i, r in sorted(hits):
    print('%-24s L%-4d %s' % (d, i, r))
print('total packages with a subtracting row1 write:', len(set(h[0] for h in hits)))
