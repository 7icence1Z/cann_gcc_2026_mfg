# -*- coding: utf-8 -*-
"""Read-only scan: classify the row1 write in every ops/radius/*/op_kernel/radius.cpp."""
import re, os, io, json

ROOT = r'D:\cann_gcc_2026_mfg\ops\radius'
rows = []
wr = re.compile(r'(a\.)?o1\[[^\]]*\]\s*=\s*(.+?);')
for d in sorted(os.listdir(ROOT)):
    f = os.path.join(ROOT, d, 'op_kernel', 'radius.cpp')
    if not os.path.isfile(f):
        continue
    txt = io.open(f, 'r', encoding='utf-8', errors='replace').read()
    lines = txt.split('\n')
    writes = []
    for idx, ln in enumerate(lines, 1):
        m = wr.search(ln)
        if m:
            rhs = m.group(2).strip()
            writes.append((idx, rhs))
    # rb: the row-1 write lines that are not the (-1/-2) filler
    real = [(i, r) for (i, r) in writes if re.fullmatch(r'-1|-2', r) is None]
    local = [(i, r) for (i, r) in real if re.search(r'-\s*(xb|yb|joff\w*|a\.px\[|a\.py\[|px\[|py\[)', r)]
    rows.append((d, len(real), local, real))

for d, n, local, real in rows:
    if local:
        print('LOCAL %-24s n=%d' % (d, n))
        for i, r in local:
            print('      L%-4d %s' % (i, r))
print('---- ALL (non-local) ----')
for d, n, local, real in rows:
    if not local:
        sample = '; '.join('L%d:%s' % (i, r) for i, r in real[:3])
        print('GLOBAL %-24s n=%d  %s' % (d, n, sample[:120]))
