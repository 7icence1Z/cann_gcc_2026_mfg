# -*- coding: utf-8 -*-
import io
import os

FILES = [
    ('AGENTS.md', 65141),
    ('build/overnight/FIRE_1118.md', None),
    ('build/shotlog.tsv', None),
    ('build/cov277/REPORT.md', None),
    ('ops/radius/v277-row0minus/NOTES.md', None),
]
for p, cap in FILES:
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%-42s %7d B  CRLF=%d  ctrl=%d %s'
          % (p, len(b), b.count(b'\r\n'), len(ctrl), ('<= %d' % cap) if cap else ''))

rows = io.open('build/shotlog.tsv', encoding='utf-8', newline='').read().strip().split('\n')
print('shotlog rows (含表头):', len(rows))
print('last row:', rows[-1])
print('gate6:', [l for l in io.open('build/cov277/gate_out.txt', encoding='utf-8').read().split('\n')
                 if 'S6' in l or 'RESULT' in l])
