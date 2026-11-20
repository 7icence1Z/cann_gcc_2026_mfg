# -*- coding: utf-8 -*-
"""Read-only: match local-row1 packages to ledger sids (via NOTES 24-hex)."""
import io, os, re

ROOT = r'D:\cann_gcc_2026_mfg'
LOCAL = ['v02', 'v100-quadrant', 'v116-suffixlocalj', 'v120-yframej', 'v121-vec-yframe',
         'v198-localj', 'v199-localboth', 'v202-localj', 'v205-row1local', 'v206-localboth',
         'v208-jmeter-local', 'v219-wraplocal', 'v249-localone', 'v250-tinycore',
         'v251-probe0local', 'v42-localj', 'v81-batchlocal', 'v191-localj',
         'v193-localboth', 'v194-localrow0', 'v220-fulllocal', 'v208-jmeter-local']

ledger = {}
for ln in io.open(os.path.join(ROOT, 'build', 'shotlog.tsv'), encoding='utf-8', errors='replace'):
    p = ln.rstrip('\n').split('\t')
    if len(p) >= 6 and p[0].startswith('2026'):
        ledger[p[2]] = (p[1], p[1], p[3], p[4])

print('%-22s %-12s %-28s %s' % ('pkg', 'sid-in-NOTES', 'ledger variant@case2', 'case2 prec'))
for pkg in LOCAL:
    d = os.path.join(ROOT, 'ops', 'radius', pkg)
    nt = os.path.join(d, 'NOTES.md')
    if not os.path.isfile(nt):
        print('%-22s %-12s %-28s %s' % (pkg, '(no NOTES)', '-', '-')); continue
    txt = io.open(nt, encoding='utf-8', errors='replace').read()
    sids = sorted(set(re.findall(r'\b[0-9a-f]{24}\b', txt)))
    hit = []
    for s in sids:
        if s in ledger:
            hit.append('%s -> %s | %s' % (s[:8], ledger[s][0], ledger[s][3].split('\t')[0].strip()[:40]))
    print('%-22s %-12s %s' % (pkg, ','.join(x[:8] for x in sids) if sids else '(none)',
                              '; '.join(hit) if hit else 'NOT IN LEDGER'))
