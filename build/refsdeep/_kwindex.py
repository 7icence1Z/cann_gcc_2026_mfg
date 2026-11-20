# -*- coding: utf-8 -*-
"""Keyword line index over the dumped docs -> build/refsdeep/_kwindex.txt (UTF-8)."""
import io, os, re

DUMP = os.path.join('build', 'refsdeep', 'dump')
OUTF = os.path.join('build', 'refsdeep', '_kwindex.txt')
FILES = ['L3963_radius_task_doc.md', 'L4585_KuaaMU_design.md', 'L4586_gcw_design.md',
         'L4587_ty1202_design.md', 'L4588_zhouzirui_design.md']

PATTERNS = [
    ('ptr', r'ptr_x|ptr_y|ptr\[|ptr\b'),
    ('batch', r'batch|Batch|批'),
    ('ign', r'ignore_same_index|same_index|loop|自环|自身'),
    ('r2', r'r\s*\*\s*r|r2|r\^2|半径平方|d2|d\^2|dist'),
    ('cmp', r'<=|<=|<[=]?|小于|小于等于|严格|等于'),
    ('index', r'索引|序号|行号|index|idx|indices'),
    ('glob', r'全局|局部|原始|偏移|offset|global|local'),
    ('topk', r'\bK\b|前 ?K|截断|取前|argsort|topk|top_k|升序|排序|最近|近邻'),
    ('layout', r'neighbors|edge_index|to_undirected|row|shape|\(2\s*,\s*E\)|2E'),
    ('sample', r'随机|采样|reservoir|蓄水池'),
]

out = []
for fn in FILES:
    text = io.open(os.path.join(DUMP, fn), 'r', encoding='utf-8', newline='').read()
    L = text.split('\n')
    if L and L[-1] == '':
        L = L[:-1]
    out.append('=' * 100)
    out.append('%s  (%d lines)' % (fn, len(L)))
    out.append('=' * 100)
    seen = {}
    for name, pat in PATTERNS:
        rx = re.compile(pat)
        for i, s in enumerate(L):
            if rx.search(s):
                seen.setdefault(i, []).append(name)
    for i in sorted(seen):
        out.append('%4d [%s] %s' % (i + 1, ','.join(seen[i]), L[i].rstrip()))
    out.append('')
    out.append('   -> %d/%d lines matched' % (len(seen), len(L)))
    out.append('')

with io.open(OUTF, 'w', encoding='utf-8', newline='\n') as g:
    g.write('\n'.join(out))
print('wrote', OUTF, 'lines=', len(out))
