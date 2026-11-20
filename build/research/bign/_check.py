#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""BIGN.md 体检：CRLF / 控制字符 / 表格列数 / 行数。只读。"""
import sys, io, re, os

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'BIGN.md')
raw = open(P, 'rb').read()
txt = raw.decode('utf-8')

bad = []
crlf = raw.count(b'\r\n')
cr = raw.count(b'\r') - crlf
if crlf:
    bad.append('CRLF x%d' % crlf)
if cr:
    bad.append('裸 CR x%d' % cr)
ctrl = [(i, hex(ord(c))) for i, c in enumerate(txt) if ord(c) < 0x20 and c not in '\n\t']
if ctrl:
    bad.append('控制字符 %r' % ctrl[:8])
if not raw.endswith(b'\n'):
    bad.append('末行缺 \\n')

lines = txt.split('\n')
if lines and lines[-1] == '':
    lines = lines[:-1]

# 表格列数：连续的 | 开头行算一个表，表内每行的未转义 | 数必须一致
rows = []      # (lineno, ncols)
tbl = []
for i, ln in enumerate(lines, 1):
    s = ln.strip()
    if s.startswith('|'):
        n = len(re.findall(r'(?<!\\)\|', s))
        tbl.append((i, n))
    else:
        if tbl:
            rows.append(tbl); tbl = []
if tbl:
    rows.append(tbl)

tbl_bad = []
for t in rows:
    counts = {}
    for i, n in t:
        counts.setdefault(n, []).append(i)
    if len(counts) > 1:
        tbl_bad.append((t[0][0], {k: v[:4] for k, v in counts.items()}))

print('file      :', P)
print('bytes     :', len(raw))
print('lines     :', len(lines))
print('tables    :', len(rows), '(rows total %d)' % sum(len(t) for t in rows))
print('CRLF      :', crlf)
print('bare CR   :', cr)
print('ctrl chars:', len(ctrl))
if tbl_bad:
    print('TABLE COLUMN MISMATCH:')
    for ln, d in tbl_bad:
        print('  table@L%d -> %s' % (ln, d))
else:
    print('table cols: OK')

h2 = [ln for ln in lines if ln.startswith('## ')]
print('sections  :', len(h2))
for h in h2:
    print('   ', h)

print('RESULT    :', 'FAIL ' + '; '.join(bad + ['table'] * bool(tbl_bad)) if bad or tbl_bad else 'PASS')
sys.exit(1 if (bad or tbl_bad) else 0)
