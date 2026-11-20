"""Recon: sizes, dtypes, r/K/bx/by histograms of the three local corpora."""
import hashlib
import io
import os
import sys
from collections import Counter

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'build', 'drawaudit'))
import caselib as CL

LOCAL = os.path.join(ROOT, 'build', 'drawaudit')
CORPORA = [
    ('old519', os.path.join(ROOT, 'build', 'check_v211', 'cases')),
    ('pairwise178', os.path.join(ROOT, 'build', 'covermatrix', 'cases')),
    ('full1800', os.path.join(ROOT, 'build', 'covermatrix', 'cases_full')),
]

out = []


def P(*a):
    s = ' '.join(str(x) for x in a)
    out.append(s)
    print(s)


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


for name, d in CORPORA:
    cases = CL.list_cases(d)
    P('===', name, d, 'n_cases', len(cases))
    idx = os.path.join(d, 'index.tsv')
    if os.path.exists(idx):
        P('  index.tsv md5', md5(idx))
    hr = Counter(); hk = Counter(); hd = Counter(); htp = Counter()
    hbx = Counter(); hby = Counter(); hign = Counter()
    hdeg = Counter(); hbxneby = Counter()
    nsum = msum = work = 0
    nmax = mmax = 0
    for f in cases:
        c, meta = CL.load(os.path.join(d, f))
        hr[repr(float(c.r))] += 1
        hk[c.k] += 1
        hd[meta['d']] += 1
        htp[c.dtype] += 1
        hbx[meta['bx']] += 1
        hby[meta['by']] += 1
        hign[int(c.ignore_same)] += 1
        hdeg[int(meta['degenerate'])] += 1
        hbxneby[int(meta['bx'] != meta['by'])] += 1
        nsum += meta['n']; msum += meta['m']; work += meta['d2pairs']
        nmax = max(nmax, meta['n']); mmax = max(mmax, meta['m'])
    P('  N sum', nsum, 'M sum', msum, 'sum(N*M)', work, 'maxN', nmax, 'maxM', mmax)
    P('  r    ', dict(sorted(hr.items(), key=lambda kv: float(kv[0]))))
    P('  K    ', dict(sorted(hk.items())))
    P('  D    ', dict(sorted(hd.items())))
    P('  dtype', dict(sorted(htp.items())))
    P('  bx   ', dict(sorted(hbx.items())))
    P('  by   ', dict(sorted(hby.items())))
    P('  ign  ', dict(sorted(hign.items())))
    P('  degen(N or M or K == 0)', dict(sorted(hdeg.items())),
      ' bx!=by', dict(sorted(hbxneby.items())))

P()
P('=== source md5 ===')
for rel in ('tools/radius_ref.py', 'tools/radius_hostsim.py', 'data/statements.md',
            'ops/radius/v262-q2rep/op_kernel/radius.cpp',
            'ops/radius/v202-faithful/op_kernel/radius.cpp',
            'ops/radius/v240-rnoquad/op_kernel/radius.cpp',
            'build/covermatrix/gen_matrix.py',
            'build/drawaudit/caselib.py',
            'build/drawaudit/recon.py'):
    P(rel, md5(os.path.join(ROOT, *rel.split('/'))))

with io.open(os.path.join(LOCAL, 'recon.txt'), 'w', encoding='utf-8',
             newline='\n') as f:
    f.write('\n'.join(out) + '\n')
