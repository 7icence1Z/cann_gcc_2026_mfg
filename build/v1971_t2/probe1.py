# -*- coding: utf-8 -*-
"""看单个 (row, slot) 差异：o0/o1 是两个独立数组（各 m*k 个 int64），不是交错。

用法: python -X utf8 -B build/v1971_t2/probe1.py <case_tag> <row>
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
OUTD = os.path.join(HERE, '_pc')

CASES = {
    'k16': ('c4-n16384-m6144-d2-k16', 6144, 16),
    'k32': ('c4-n16384-m6144-d2-k32', 6144, 32),
    'm12k': ('c4-n20480-m12288-d2-k16', 12288, 16),
    'ign': ('ign-d2-n16384-m16384-k16', 16384, 16),
}
tag = sys.argv[1] if len(sys.argv) > 1 else 'k16'
row = int(sys.argv[2]) if len(sys.argv) > 2 else 1732
name, m, k = CASES[tag]
E = m * k

T = {}
for col in ('ON', 'PAR'):
    p = os.path.join(OUTD, 'd.%s.%s.txt' % (name, col))
    with io.open(p, 'rb') as f:
        t = f.read().split()
    assert len(t) >= 2 * E, (len(t), 2 * E)
    T[col] = t

print('case=%s  tokens=%d  2*m*k=%d  k=%d  row=%d' % (name, len(T['ON']), 2 * E, k, row))


def row_of(col, r, which):
    base = 0 if which == 0 else E
    o = base + r * k
    return [T[col][o + i].decode() for i in range(k)]


for which, nm in ((0, 'o0'), (1, 'o1')):
    a = row_of('ON', row, which)
    b = row_of('PAR', row, which)
    print('  %s ON : %s' % (nm, ' '.join('%6s' % v for v in a)))
    print('  %s PAR: %s' % (nm, ' '.join('%6s' % v for v in b)))

# 整份文件里这个 id 出现在哪些行（o1 数组）
tgt = row_of('PAR', row, 0)[0]
print('')
print('该行 o0[0] = %s' % tgt)
ON1 = [T['ON'][E + i].decode() for i in range(E)]
PA1 = [T['PAR'][E + i].decode() for i in range(E)]
extra = T['ON'][E + row * k + 5].decode()
print('ON 多出来的 id = %s ；在 PAR 的 o1 里出现在行 %s'
      % (extra, sorted({i // k for i, v in enumerate(PA1) if v == extra})[:12]))
print('同一 id 在 ON 的 o1 里出现在行 %s'
      % (sorted({i // k for i, v in enumerate(ON1) if v == extra})[:12]))
nb = sorted({i // k for i, v in enumerate(ON1) if v != PA1[i]})
print('ON 与 PAR 所有不同的 o1 位置所属行: %s' % nb)
