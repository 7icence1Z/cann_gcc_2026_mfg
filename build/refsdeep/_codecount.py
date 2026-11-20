# -*- coding: utf-8 -*-
"""Substantiate REPORT §5: how much real code is in each doc?"""
import io, os

D = os.path.join('build', 'refsdeep', 'dump')
DOCS = ['L4585_KuaaMU_design.md', 'L4586_gcw_design.md',
        'L4587_ty1202_design.md', 'L4588_zhouzirui_design.md',
        'L3963_radius_task_doc.md']
MARK = ['#include', 'GetWorkspaceSizes', 'extern "C"', 'aclrtMalloc',
        '__global__', 'TQue<', 'LocalTensor<', 'def forward', 'torch.ops.']

rows = []
for fn in DOCS:
    ls = open(os.path.join(D, fn), 'rb').read().split(b'\n')
    txt = [x.decode('utf-8') for x in ls]
    fences = [i + 1 for i, x in enumerate(txt) if x.strip().startswith('```')]
    blocks = []
    for a, b in zip(fences[0::2], fences[1::2]):
        blocks.append((a, b, b - a - 1))
    big = max([x[2] for x in blocks], default=0)
    hits = []
    for k in MARK:
        for i, x in enumerate(txt):
            if k in x:
                hits.append('%s@%d' % (k, i + 1))
    rows.append((fn, len(blocks), sum(x[2] for x in blocks), big, hits))

out = []
out.append('doc                          代码块数  代码行数  最大块  实现特征命中')
for fn, nb, nl, big, hits in rows:
    out.append('%-28s %6d %8d %6d  %s' % (fn[:28], nb, nl, big,
                                          ', '.join(hits) if hits else '(none)'))
dst = os.path.join('build', 'refsdeep', '_codecount.txt')
with io.open(dst, 'w', encoding='utf-8', newline='\n') as g:
    g.write(u'\n'.join(out) + u'\n')
print('\n'.join(out).encode('ascii', 'replace').decode('ascii'))
