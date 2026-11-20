# -*- coding: utf-8 -*-
"""把 code_cann.jsonl 里 radius/KNN 相关记录按 id 导出全文到产物目录，并打一张清单。"""
import json, io, os, re

BASE = r'refs/算子库_JSONL数据集/算子库_JSONL'
OUT = r'build/research/web-recon'
DUMP = os.path.join(OUT, 'dump')
os.makedirs(DUMP, exist_ok=True)

WANT = {
    '9b502684d301': 'KuaaMU_design.md',
    'f50b26256f34': 'gcw_HFxe2py0_design.md',
    '6458186e7c51': 'ty1202_design.md',
    '00b4c587b848': 'zhouzirui_design.md',
    'ce9b5f576971': 'radius_task_doc.md',
    'be3a0758f1a2': 'knn_littlesun2007_design.md',
    '546f8c541cc6': 'knn_c18prefix63_design.md',
    '5222125091dc': 'static_multimap_design.md',
}

rows = []
with io.open(os.path.join(BASE, 'code_cann.jsonl'), encoding='utf-8') as f:
    for ln, line in enumerate(f, 1):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        txt = d.get('content') or d.get('text') or d.get('code') or ''
        if not isinstance(txt, str):
            continue
        if not re.search(r'radius|knn|KNN|ball_query|BallQuery', txt + d.get('path', '')):
            continue
        rows.append((ln, d.get('id'), d.get('path', ''), d.get('file', ''), len(txt),
                     'radius' if 'adius' in txt else '', 'knn' if 'knn' in txt.lower() else ''))
        if d.get('id') in WANT:
            with io.open(os.path.join(DUMP, WANT[d['id']]), 'w', encoding='utf-8', newline='\n') as g:
                g.write(txt)
with io.open(os.path.join(OUT, 'code_hits_list.tsv'), 'w', encoding='utf-8', newline='\n') as g:
    g.write('line\tid\tlen\ttags\tpath\n')
    for r in rows:
        g.write('%d\t%s\t%d\t%s\t%s\n' % (r[0], r[1], r[4], (r[5] + r[6]), r[2]))
print('rows', len(rows))
for r in rows:
    print(r[0], r[1], r[4], r[5] + r[6], r[2][-90:])
