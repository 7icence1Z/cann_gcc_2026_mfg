# -*- coding: utf-8 -*-
"""List tracked .md files and flag stale status markers."""
import io, subprocess, sys

out = subprocess.run(['git', 'ls-files', '-z', '*.md'], stdout=subprocess.PIPE).stdout
files = [f.decode('utf-8') for f in out.split(b'\x00') if f]
print('tracked md:', len(files))

pats = ['94 炮', '剩 48', '发了 2 发', '00:3x 决定不再发炮', '111 炮', '111 发', 'SETTLE_1119']
hits = {}
for rel in files:
    try:
        txt = io.open(rel, encoding='utf-8', newline='').read()
    except Exception as e:
        print('  !! read fail', rel, e)
        continue
    for i, line in enumerate(txt.split('\n'), 1):
        for p in pats:
            if p in line:
                hits.setdefault(p, []).append((rel, i, line.strip()[:110]))

for p in pats:
    rows = hits.get(p, [])
    print(f'\n### {p}  ({len(rows)})')
    for rel, i, l in rows[:25]:
        print(f'  {rel}:{i}: {l}')
    if len(rows) > 25:
        print(f'  ... +{len(rows)-25}')
