# -*- coding: utf-8 -*-
"""Verify build/refsgolden/REPORT.md: LF-only, no control chars, and
spot-check that every quoted source line still matches its source file."""
import io, re

p = 'build/refsgolden/REPORT.md'
raw = open(p, 'rb').read()
print('bytes', len(raw))
print('crlf', raw.count(b'\r\n'), 'lone_cr', raw.count(b'\r') - raw.count(b'\r\n'))
ctrl = [c for c in raw.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('ctrl_chars', len(ctrl), [hex(ord(c)) for c in ctrl[:10]])
txt = raw.decode('utf-8')
lines = txt.split('\n')
print('lines', len(lines) - 1)

checks = [
    ('data/statements.md', 253),
    ('data/statements.md', 271),
    ('data/statements.md', 310),
    ('build/refsdeep/dump/L4585_KuaaMU_design.md', 176),
    ('build/refsdeep/dump/L4586_gcw_design.md', 323),
    ('build/refsdeep/dump/L4586_gcw_design.md', 335),
    ('build/refsdeep/dump/L4587_ty1202_design.md', 288),
    ('build/refsdeep/dump/L4587_ty1202_design.md', 318),
    ('build/refsdeep/dump/L4588_zhouzirui_design.md', 437),
    ('build/refsdeep/dump/L4588_zhouzirui_design.md', 445),
    ('build/refsdeep/dump/DA48_localj_analysis.md', 115),
    ('build/goldenhunt/ops-gnn-radius-golden.py', 22),
    ('build/goldenhunt/ops-gnn-radius-golden.py', 47),
    ('build/goldenhunt/ops-gnn-test-radius.py', 253),
]
for f, ln in checks:
    src = io.open(f, encoding='utf-8', newline='').read().split('\n')
    s = src[ln - 1].strip()
    # find the line in the report that starts with the same content (first 60 chars)
    key = s[:60]
    hit = [i + 1 for i, l in enumerate(lines) if key and key in l]
    print('%-2s %s:%d  quote<=60ch matched_at=%s' % ('OK' if hit else 'MISS', f, ln, hit[:3]))
    if not hit:
        print('     source:', s[:120])
