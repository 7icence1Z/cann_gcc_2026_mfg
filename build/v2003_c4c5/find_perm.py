# -*- coding: utf-8 -*-
"""queried-row 置换诊断：子包写出的每一行，是否等于父包**另一行**的内容？
用法：python -B build/v2003_c4c5/find_perm.py [K]
读 _run/dbg.B_c.txt / _run/dbg.B_p.txt（由 dbg_tok.py 最近一次运行留下）。
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
OUTD = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_run')
K = int(sys.argv[1]) if len(sys.argv) > 1 else 64


def parse(path):
    t = io.open(path, 'rb').read().split()
    E = int(t[0])
    o0 = [int(x) for x in t[1:1 + E]]
    o1 = [int(x) for x in t[1 + E:1 + 2 * E]]
    return E, o0, o1


E, c0, c1 = parse(os.path.join(OUTD, 'dbg.B_c.txt'))
_, p0, p1 = parse(os.path.join(OUTD, 'dbg.B_p.txt'))
R = E // K
print('E=%d rows=%d K=%d' % (E, R, K))

key = {}
for r in range(R):
    key.setdefault((tuple(p0[r * K:(r + 1) * K]), tuple(p1[r * K:(r + 1) * K])), []).append(r)

hit = 0
perm = []
self_same = 0
for r in range(R):
    kk = (tuple(c0[r * K:(r + 1) * K]), tuple(c1[r * K:(r + 1) * K]))
    tgt = key.get(kk)
    if tgt is None:
        continue
    hit += 1
    if r in tgt:
        self_same += 1
    else:
        perm.append((r, tgt[0]))
print('子包行 == 父包某行 : %d / %d' % (hit, R))
print('  其中行号不变（正确） : %d' % self_same)
print('  其中行号被换到别处   : %d' % len(perm))
for a, b in perm[:10]:
    print('    子行 %d 的内容 == 父行 %d 的内容' % (a, b))

# 行 0 到底等于谁的
k0 = (tuple(c0[0:K]), tuple(c1[0:K]))
print('子行 0 的 o0 =', c0[0:K])
print('子行 0 的 o1 =', c1[0:K])
print('父行 0 的 o0 =', p0[0:K])
print('父行 0 的 o1 =', p1[0:K])
print('子行 0 匹配父行:', key.get(k0))
