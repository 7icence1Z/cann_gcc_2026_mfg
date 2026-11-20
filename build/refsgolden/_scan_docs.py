# -*- coding: utf-8 -*-
import io, re

pats = {
    'suffix':   r'ptr_x\[b\]\s*,\s*(n|N)\b|到\s*n\b|\u5230\u672b\u5c3e|\u540e\u7f00|suffix',
    'split':    r'i\s*\*\s*By|By\s*//\s*M|\u5747\u5206|bucketize|searchsorted|\u4e8c\u5206',
    'asc':      r'\u5347\u5e8f|ascending',
    'numbering':r'\u5168\u5c40\u53f7|\u5168\u5c40\u5e8f\u53f7|global index|\u5c40\u90e8\u53f7|\u6279\u5185\u53f7|\u5c40\u90e8\u7d22\u5f15',
}
files = ['L4585_KuaaMU_design', 'L4586_gcw_design', 'L4587_ty1202_design', 'L4588_zhouzirui_design']
for f in files:
    p = 'build/refsdeep/dump/%s.md' % f
    txt = io.open(p, encoding='utf-8', newline='').read().split('\n')
    print('==', f, len(txt) - 1, 'lines')
    for name, pat in pats.items():
        hits = [(i + 1, l.strip()) for i, l in enumerate(txt) if re.search(pat, l)]
        print('   %-10s %d' % (name, len(hits)))
        for ln, l in hits[:8]:
            print('      L%d: %s' % (ln, l[:170]))
