# -*- coding: utf-8 -*-
"""只读：把算子库里所有 `ArithProgression` 的**完整调用行 + 上下文**挖出来，
重点找 "ArithProgression 造字节偏移表 → Gather 消费" 的完整范式。"""
import glob
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL'

recs = []
for p in sorted(glob.glob(os.path.join(ROOT, '*.jsonl'))):
    fn = os.path.basename(p)
    if fn in ('index.jsonl', 'docs_analysis.jsonl'):
        continue
    with io.open(p, encoding='utf-8', errors='replace') as f:
        for ln, line in enumerate(f, 1):
            if 'ArithProgression' not in line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            c = r.get('content') or ''
            if not isinstance(c, str) or 'ArithProgression' not in c:
                continue
            recs.append(dict(file=fn, ln=ln, op=r.get('operator', ''), team=r.get('team', ''),
                             season=r.get('season', ''), f=r.get('file', ''), c=c))

print('命中记录: %d\n' % len(recs))
print('=== 每条记录：season/team/op/file + ArithProgression 完整行 ===')
for r in recs:
    lines = r['c'].split('\n')
    idxs = [i for i, s in enumerate(lines) if 'ArithProgression' in s]
    tag = '%s|%s|%s|%s' % (r['season'][:8], r['team'][:14], r['op'][:22], r['f'][:26])
    print('\n--- %s  (%s ln%d) ---' % (tag, r['file'], r['ln']))
    for i in idxs:
        lo, hi = max(0, i - 3), min(len(lines), i + 4)
        for j in range(lo, hi):
            mark = '>>' if j == i else '  '
            print('%s %s' % (mark, lines[j].rstrip()[:200]))

# 单独找 ArithProgression + Gather 同时出现的记录（完整范式）
print('\n\n=== 同时含 ArithProgression 与 Gather 的记录（范式候选）===')
n = 0
for r in recs:
    if 'Gather' not in r['c']:
        continue
    n += 1
    if n > 3:
        continue
    print('\n===== %s|%s|%s|%s =====' % (r['season'][:8], r['team'][:14], r['op'][:22], r['f'][:30]))
    lines = r['c'].split('\n')
    idxs = [i for i, s in enumerate(lines)
            if 'ArithProgression' in s or 'Gather' in s]
    shown = set()
    for i in idxs:
        lo, hi = max(0, i - 2), min(len(lines), i + 3)
        for j in range(lo, hi):
            if j in shown:
                continue
            shown.add(j)
            mark = '>>' if 'ArithProgression' in lines[j] or 'Gather' in lines[j] else '  '
            print('%s %s' % (mark, lines[j].rstrip()[:190]))
print('\n(ArithProgression+Gather 同现记录共 %d 条)' % n)
