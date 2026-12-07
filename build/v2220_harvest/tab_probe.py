# -*- coding: utf-8 -*-
"""把 _probe.log（每用例两行）与门禁用例名对齐，打印 markdown 表。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = 'D:/cann_gcc_2026_mfg'

# 用例名（按门禁执行顺序，取自已跑完的 _final_suite.out）
names = []
for line in io.open(ROOT + '/build/v2220_harvest/_final_suite.out', encoding='utf-16', newline=''):
    m = re.match(r'^(\S+)\s+(b\d+)\s+(PASS|FAIL)', line.strip())
    if m:
        names.append('%s %s' % (m.group(1), m.group(2)))
print('cases parsed:', len(names))

L = [l.rstrip() for l in io.open(ROOT + '/build/v2220_harvest/_probe.log',
                                encoding='utf-8', newline='')]
print('probe lines:', len(L))


def kv(s):
    d = {}
    for k, v in re.findall(r'(\w+)=(-?\d+)', s):
        d[k] = int(v)
    return d


recs = []
for i in range(0, len(L), 2):
    a, b = kv(L[i]), kv(L[i + 1])
    d = dict(a)
    d.update({k: v for k, v in b.items() if k.startswith('al') or k.startswith('as')})
    g = {}
    for k, v in re.findall(r'(\d+):(\d+)', L[i + 1]):
        g[int(k)] = int(v)
    d['gate'] = g
    recs.append(d)

hdr = ('| 用例 | al→as | E1 命中/批 | !spOK 臂批 | qTailB | 门位图(崩在哪) | E3 阶梯 | T3层 | nlow | nm0>0 |')
print(hdr)
print('|---|---|---|---|---|---|---|---|---|---|')
for n, r in zip(names, recs):
    g = r['gate']
    nz = ['%d:%d' % (k, v) for k, v in sorted(g.items()) if v]
    gate = ' '.join(nz) if nz else '-'
    why = ''
    for k, v in sorted(g.items()):
        if v and k == 13:
            why = ' (nb<2)'
        elif v and k == 12:
            why = ' (kW)'
        elif v and k == 14:
            why = ' (nb*as>pcap)'
        elif v and k == 11:
            why = ' (2nbkk8>pcap)'
    al = r.get('al', -1)
    as_ = r.get('as', -1)
    print('| `%s` | %s→%s | %d/%d | %d | %d | %s%s | %d | %d | %d | %d |' % (
        n, '-' if al < 0 else al, '-' if as_ < 0 else as_,
        r.get('e1_as_ne_al', 0), r.get('e1_calls', 0),
        r.get('e2_else_arm', 0), r.get('e2_qtailB', 0), gate, why,
        r.get('e3_ladder', 0), r.get('e3_t2', 0), r.get('e3_low', 0), r.get('e3_hit', 0)))
