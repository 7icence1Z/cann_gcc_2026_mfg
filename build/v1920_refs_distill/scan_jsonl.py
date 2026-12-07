# -*- coding: utf-8 -*-
"""Scan refs/算子库_JSONL数据集 for high-value ops (point cloud / microsecond / eigh)."""
import json, re, collections, sys, os

import glob as _glob
_c = _glob.glob('refs/*_JSONL*/*/index.jsonl')
ROOT = os.path.dirname(_c[0]) if _c else None
print('ROOT =', ROOT)
PAT = re.compile(r'eigh|radius|ball.?query|knn|furthest|point.?cloud|segment|csr|compress', re.I)

def scan_index():
    p = os.path.join(ROOT, 'index.jsonl')
    docs = []
    for line in open(p, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        blob = ' '.join(str(d.get(k) or '') for k in ('operator', 'path', 'file', 'summary'))
        if PAT.search(blob):
            docs.append(d)
    print('== index.jsonl docs matching pattern: %d ==' % len(docs))
    return docs

def scan_code(fname, limit=40):
    p = os.path.join(ROOT, fname)
    hits = collections.Counter()
    rows = []
    n = 0
    for line in open(p, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        n += 1
        d = json.loads(line)
        op = str(d.get('operator') or '')
        fl = str(d.get('file') or '')
        if PAT.search(op) or PAT.search(fl):
            key = '%s | %s | %s' % (op, d.get('season'), d.get('team'))
            hits[key] += 1
            rows.append((op, d.get('season'), d.get('team'), fl, d.get('lines'), d.get('bytes')))
    print('== %s: %d rows, %d matching ==' % (fname, n, len(rows)))
    for k, v in hits.most_common(30):
        print('%5d  %s' % (v, k))
    return rows

if __name__ == '__main__':
    docs = scan_index()
    for d in docs[:60]:
        print('-', d.get('category'), '|', d.get('path'), '|', (d.get('summary') or '')[:110].replace('\n', ' '))
