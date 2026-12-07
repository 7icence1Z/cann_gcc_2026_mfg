# -*- coding: utf-8 -*-
"""把 check_scope 的越界清单**按区域聚合**打印出来。

为什么需要：`check_scope.py --check` 每档只印前 60 条（`handoff/gpt/tools/check_scope.py` L240），
87 条越界里只看得到 60 条，**没法判断哪些是自己的、哪些是别人的**。
本脚本读同一份 `BASE.list.gz`（path -> size, mtime_ns）做同样的 sweep，只做**分组计数 + 全量列出**，
不改任何文件。判据与 check_scope 的 tier() 逐条对齐（L199-L219）。

用法： python -X utf8 -B build\\c6nb_scope_detail.py
"""
import gzip
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BASE_LIST = os.path.join(REPO, 'handoff', 'gpt', 'BASE.list.gz')
BASE_JSON = os.path.join(REPO, 'handoff', 'gpt', 'BASE.json')
GOK = 'handoff/gpt/'
NEW_VARIANT_RE = re.compile(r'^ops/radius/v\d+[0-9A-Za-z_.-]*/')
NEW_BUILD_RE = re.compile(r'^build/')


def sweep():
    rec = {}
    for root, dirs, files in os.walk(REPO):
        rel = os.path.relpath(root, REPO).replace('\\', '/')
        if rel == '.':
            dirs[:] = [d for d in dirs if d != '.git']
        for d in list(dirs):
            if (rel + '/' + d).lstrip('./') == 'handoff/gpt':
                dirs.remove(d)
        for f in files:
            p = os.path.join(root, f)
            rp = os.path.relpath(p, REPO).replace('\\', '/')
            try:
                st = os.stat(p)
            except OSError:
                continue
            rec[rp] = (st.st_size, st.st_mtime_ns)
    return rec


def tier(p, kind):
    if p.startswith(GOK):
        return 'ok'
    if p.startswith('handoff/'):
        return 'warn'
    if kind == 'add' and (NEW_VARIANT_RE.match(p) or NEW_BUILD_RE.match(p)):
        return 'ok'
    return 'fail'


def area(p):
    parts = p.split('/')
    if len(parts) >= 2 and parts[0] == 'ops':
        return '/'.join(parts[:3])
    if len(parts) >= 2:
        return '/'.join(parts[:2])
    return p


old = {}
with gzip.open(BASE_LIST, 'rt', encoding='utf-8') as f:
    for line in f:
        q = line.rstrip('\n').split('\t')
        if len(q) == 3:
            old[q[0]] = (int(q[1]), int(q[2]))
new = sweep()

meta = io.open(BASE_JSON, encoding='utf-8').read()
print('BASE: %s' % meta.replace('\n', ' ')[:200])
print('BASE.list 条目 %d / 现在 %d' % (len(old), len(new)))
print('')

buckets = {}
for p, v in old.items():
    if p in new and new[p] != v:
        buckets.setdefault((tier(p, 'mod'), 'mod', area(p)), []).append(p)
    elif p not in new:
        buckets.setdefault((tier(p, 'del'), 'del', area(p)), []).append(p)
for p in new:
    if p not in old:
        buckets.setdefault((tier(p, 'add'), 'add', area(p)), []).append(p)

print('%-6s %-5s %-46s %5s' % ('档', '种类', '区域', '条数'))
for (t, kind, a) in sorted(buckets):
    print('%-6s %-5s %-46s %5d' % (t.upper(), kind, a, len(buckets[(t, kind, a)])))
print('')
for (t, kind, a) in sorted(buckets):
    if t != 'fail':
        continue
    print('---- FAIL %s @ %s ----' % (kind, a))
    for p in sorted(buckets[(t, kind, a)])[:200]:
        print('   %s' % p)
print('')
tot = sum(len(v) for (t, k, a), v in buckets.items() if t == 'fail')
print('FAIL 总计 %d 条' % tot)
