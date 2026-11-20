# -*- coding: utf-8 -*-
"""流式扫描 JSONL 数据集，找出与 radius / 近邻检索相关的记录。只读，不改任何原文件。"""
import json, io, os, sys, re

BASE = r'refs/算子库_JSONL数据集/算子库_JSONL'
OUT = r'build/research/web-recon'
os.makedirs(OUT, exist_ok=True)

PAT = re.compile(r'radius|Radius|fixed_radius|nearby|neighbor|knn|KNN|近邻|d2\s*<=\s*r', re.I)

def scan_index():
    rows = []
    with io.open(os.path.join(BASE, 'index.jsonl'), encoding='utf-8') as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            blob = ' '.join(str(d.get(k, '')) for k in ('operator', 'summary', 'path', 'team', 'category'))
            if PAT.search(blob):
                rows.append((ln, d))
    return rows

def main():
    rows = scan_index()
    with io.open(os.path.join(OUT, 'index_radius_hits.txt'), 'w', encoding='utf-8', newline='\n') as g:
        g.write('index.jsonl 命中 %d 条\n' % len(rows))
        for ln, d in rows:
            g.write('[L%d] id=%s team=%s op=%s file=%s lines=%s\n    summary=%s\n' % (
                ln, d.get('id'), d.get('team'), d.get('operator'), d.get('file'),
                d.get('lines'), str(d.get('summary'))[:300]))
    print('index hits:', len(rows))

if __name__ == '__main__':
    main()
