# -*- coding: utf-8 -*-
"""Second-pass attribution: group totals, v2323 lineage, UB/LocalTensor invariance."""
import json, re, os, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = {
    'A': 'ops/radius/v2202-c5-cidfold/op_kernel/radius.cpp',
    'C': 'ops/radius/v2323-v2202-best/op_kernel/radius.cpp',
    'B': 'ops/radius/v2335-us4-fma/op_kernel/radius.cpp',
}

def lines(p):
    with open(os.path.join(ROOT, p), encoding='utf-8', newline='') as f:
        return f.read().split('\n')

L = {k: lines(v) for k, v in P.items()}
D = json.load(open(os.path.join(ROOT, 'build', 'kdiff_out.json'), encoding='utf-8'))

# scope by explicit B ranges (verified from symbol grep)
SCOPE = [
    (1, 1, 'file-scope FPGATE_LAND shim', 'dead(真机不定义该宏)'),
    (2, 4, 'RadiusSmallDirect', 'µs'),
    (5, 7, 'RadiusUbDirect', 'ms'),
    (8, 9, 'struct RadiusCsrUB<DD>', 'ms/CSR'),
    (10, 20, 'RadiusGlobalCSR<DD,FP16,SyncFn>', 'ms/CSR'),
]

def group_of(idx):
    for a, b, name, path in SCOPE:
        if a <= idx <= b:
            return name, path
    return '?', '?'

hs = D['A->B']
print('total net bytes incl. newline =', sum(h['net_bytes'] + h['net_lines'] for h in hs))
print('total net lines =', sum(h['net_lines'] for h in hs))
print('total eff net lines =', sum(h['eff_net_lines'] for h in hs))
print('total eff net bytes =', sum(h['eff_net_bytes'] for h in hs))
from collections import OrderedDict
g = OrderedDict()
for h in hs:
    name, path = group_of(h['idx'])
    key = (name, path)
    v = g.setdefault(key, dict(n=0, nb=0, el=0, eb=0, l0=h['b_range'][0], l1=h['b_range'][1], hl=[]))
    v['n'] += 1
    v['nb'] += h['net_bytes'] + h['net_lines']
    v['el'] += h['eff_net_lines']
    v['eb'] += h['eff_net_bytes']
    v['l1'] = h['b_range'][1]
    v['hl'].append(h['idx'])
tot = sum(h['net_bytes'] + h['net_lines'] for h in hs)
for (name, path), v in g.items():
    print(f'{name:38s} {path:22s} hunks={v["hl"]} lines {v["l0"]}-{v["l1"]} '
          f'bytes={v["nb"]:+6d} ({100.0*v["nb"]/tot:5.1f}%) effL={v["el"]:+d} effB={v["eb"]:+d}')

# v2323 subset check: each A->C hunk's added lines must appear in A->B
AC = D['A->C']
AB = D['A->B']
def added_lines(arr, h):
    return arr[h['a_range'][0]-1:h['b_range'][0]-1] if False else None
# simpler: reconstruct added chunks from B side? use b_head equality
ok = 0
for hc in AC:
    hit = [hb for hb in AB if hb['b_head'][:200] == hc['b_head'][:200] and hb['removed'] == hc['removed']]
    print('C hunk', hc['idx'], '->', [x['idx'] for x in hit], 'b_head_eq', bool(hit))
    ok += bool(hit)
print('C hunks matched in B:', ok, '/', len(AC))

# LocalTensor decls inside SmallDirect (A lines 2289-2924, B 2302-2948)
for tag, r in (('A', (2289, 2924)), ('B', (2302, 2948))):
    cnt = 0
    for i in range(r[0], r[1]):
        if 'LocalTensor' in L[tag][i-1] and ';' in L[tag][i-1]:
            cnt += 1
    print(tag, 'LocalTensor decls in SmallDirect-ish:', cnt)

# key identifiers
KEYS = ['rampL', 'ubEndR', 'oRM', 'S4PACK', 'VECSLOW', 'C3AS', 'IGNLANE', 'MulAddDst',
        'FPGATE_LAND', 'pXY', 'gXY', 'nm0', 'hcap2', 'f16s', 'segA']
for k in KEYS:
    print(f'{k:12s}', {t: L[t].count(k) if False else sum(1 for x in L[t] if k in x) for t in 'ACB_'.strip('_')})
