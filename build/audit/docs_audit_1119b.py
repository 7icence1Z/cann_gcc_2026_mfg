# -*- coding: utf-8 -*-
"""只审"人维护的权威文档"，历史报告不改（但要点名它们已被超越）。只读。"""
import io
import os
import re
import time

ROOT = r'D:\cann_gcc_2026_mfg'
TARGETS = []
for rel in [
    'AGENTS.md', 'README.md',
    'ops/radius/CONTRACT.md',
    'data/STATEMENT_MAP.md',
    'build/overnight/FIRE_1119.md',
    'build/overnight/FIRE_1118.md',
    'build/asks/README.md',
    'build/asks/PASTE_ONE.md',
    'build/remote/ut/NOTES_UT.md',
    'build/audit/DOC_AUDIT_1119.md',
]:
    TARGETS.append(rel)
for d in ['ops/radius', 'docs/real-machine', 'build/asks']:
    base = os.path.join(ROOT, d.replace('/', os.sep))
    for dp, dns, fns in os.walk(base):
        dns[:] = [x for x in dns if x not in ('.git', 'node_modules')]
        for fn in fns:
            if fn.lower().endswith('.md'):
                TARGETS.append(os.path.relpath(os.path.join(dp, fn), ROOT))

# 只保留 NOTES.md / 顶层 md（ops/radius 下太多历史包，只挑 v27x 以后）
sel = []
for rel in TARGETS:
    rel2 = rel.replace('\\', '/')
    if rel2.startswith('ops/radius/v'):
        m = re.match(r'ops/radius/v(\d+)', rel2)
        if not m or int(m.group(1)) < 270:
            continue
    sel.append(rel2)
sel = sorted(set(sel))

MARK = [
    ('v256', re.compile(r'v256')),
    ('next', re.compile(r'下一发')),
    ('quota', re.compile(r'额度')),
    ('todo', re.compile(r'待填|TODO')),
    ('anchor', re.compile(r'锚点尺')),
    ('p992', re.compile(r'9[0-9]\s*/\s*9[0-9]')),
    ('shotn', re.compile(r'(\d{2,3})\s*炮')),
]

print('%-52s %7s %5s %-16s %s' % ('path', 'bytes', 'lines', 'mtime', 'markers'))
rows = []
for rel in sel:
    p = os.path.join(ROOT, rel.replace('/', os.sep))
    if not os.path.exists(p):
        print('MISSING %s' % rel)
        continue
    st = os.stat(p)
    with io.open(p, 'r', encoding='utf-8', errors='replace', newline='') as f:
        t = f.read()
    hits = [(k, len(rx.findall(t))) for k, rx in MARK if rx.search(t)]
    cnt = ' '.join('%s×%d' % (k, n) for k, n in hits)
    shotn = [int(x) for x in re.findall(r'(\d{2,3})\s*炮', t)]
    rows.append((rel, st.st_size, t, shotn))
    print('%-52s %7d %5d %-16s %s' % (rel, st.st_size, t.count('\n') + 1,
                                      time.strftime('%m-%d %H:%M', time.localtime(st.st_mtime)), cnt))

print('\n== 每个文件里出现过的最大“N 炮” ==')
for rel, size, t, shotn in rows:
    if shotn:
        print('  %-50s max=%d' % (rel, max(shotn)))
