import os, re

d = r'build/research/2dtile/_suite'
for v in ('v2180-c4-g40', 'v2136-c2-thin-unlock'):
    for t in ('A', 'B'):
        f = os.path.join(d, '_tu_%s_%s.cpp' % (v, t))
        if not os.path.exists(f):
            print('%-24s %s  (missing)' % (v, t))
            continue
        s = open(f, encoding='utf-8', errors='replace').read()
        print('%-24s %s  size=%-8d CSRUB<2>=%-3d CSRUB<3>=%-3d RadiusGlobalCSR<=%-3d'
              % (v, t, len(s), s.count('RadiusCsrUB<2>'), s.count('RadiusCsrUB<3>'),
                 s.count('RadiusGlobalCSR<')))
for v in ('v2180-c4-g40', 'v2136-c2-thin-unlock'):
    for t in ('A', 'B'):
        p = os.path.join(d, '%s_%s.exe' % (v, t))
        print('%-24s %s exe: %s' % (v, t, (str(os.path.getsize(p)) + ' B') if os.path.exists(p) else 'MISSING'))
