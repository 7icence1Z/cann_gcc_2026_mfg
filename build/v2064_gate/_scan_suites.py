# -*- coding: utf-8 -*-
"""[v2064] 扫描冻结门禁的用例矩阵，取 max E = m*k（对齐 g_bigbuf 的容量）。"""
import ast
import io
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

ROW = re.compile(
    r"\(\s*'([^']+)'\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9.]+)\s*,"
    r"\s*'(\w+)'\s*,\s*(True|False)\s*,\s*(True|False)\s*,\s*(\d+)\s*\)")

for f, kind in (('_suite_vec.py', 'vec'), ('_suite_seg.py', 'seg')):
    txt = io.open(os.path.join(ROOT, 'build', f), encoding='utf-8').read()
    m = re.search(r'^CASES = \[\n(.*?)^\]', txt, re.S | re.M)
    body = m.group(1)
    if kind == 'vec':
        rows = ROW.findall(body)
        es = [(r[0], int(r[2]) * int(r[4])) for r in rows]
    else:
        body = '\n'.join(l.split('#')[0] for l in body.split('\n'))
        rows = ast.literal_eval('[' + body + ']')
        es = [(r[0], r[2] * r[4]) for r in rows]
    es.sort(key=lambda x: -x[1])
    print(f, len(rows), 'maxE=', es[0], 'top3=', es[:3])
