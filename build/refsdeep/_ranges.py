# -*- coding: utf-8 -*-
"""Dump the exact line ranges I intend to quote, one block per file, so the
REPORT can be built from real bytes instead of transcription."""
import io, os

D = os.path.join('build', 'refsdeep', 'dump')
SPEC = [
    ('L4585_KuaaMU_design.md', [(18, 18), (36, 45), (78, 92), (166, 186)]),
    ('L4586_gcw_design.md', [(80, 90), (114, 140), (318, 340), (360, 385), (435, 445)]),
    ('L4587_ty1202_design.md', [(100, 126), (235, 245), (285, 325)]),
    ('L4588_zhouzirui_design.md', [(140, 150), (180, 202), (425, 450), (485, 500), (525, 535)]),
    ('L3963_radius_task_doc.md', [(1, 16), (50, 70), (78, 100), (100, 128)]),
    ('DA48_localj_analysis.md', [(80, 90), (110, 120)]),
]

out = []
for fn, ranges in SPEC:
    raw = open(os.path.join(D, fn), 'rb').read()
    assert b'\r' not in raw, fn
    lines = raw.split(b'\n')
    for a, b in ranges:
        out.append(u'===== %s  L%d-%d =====' % (fn, a, b))
        for n in range(a, b + 1):
            out.append(u'%4d| %s' % (n, lines[n - 1].decode('utf-8')))
        out.append(u'')
dst = os.path.join('build', 'refsdeep', '_quote_ranges.txt')
with io.open(dst, 'w', encoding='utf-8', newline='\n') as g:
    g.write(u'\n'.join(out) + u'\n')
print('wrote', dst, len(out), 'file lines:', sum(1 for _ in open(dst, encoding='utf-8')))
