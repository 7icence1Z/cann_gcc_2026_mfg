# -*- coding: utf-8 -*-
"""Read-only grep over repo notes for c3 cost evidence (no fire, no code change)."""
import io, os, sys

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pats = sys.argv[1:] or ['nostore', 'probe-nohit', 'probe-nostore']
n = 0
for dp, dn, fn in os.walk(root):
    low = dp.lower()
    if '\\.git' in low or 'refs' in low or 'handoff' in low:
        continue
    for f in fn:
        if not f.endswith('.md'):
            continue
        p = os.path.join(dp, f)
        try:
            t = io.open(p, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        for pat in pats:
            if pat.lower() in t.lower():
                print('==', os.path.relpath(p, root), '[', pat, ']')
                n += 1
                break
print('files matched:', n)
