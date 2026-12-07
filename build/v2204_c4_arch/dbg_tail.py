# -*- coding: utf-8 -*-
"""只跑 dense-d2（唯一 tail>0 的用例），把 P（父包 CSR）与 N（本包 CSR）的输出逐记录对差，
定位「向量补尾」到底把哪一条查询的哪一段写错了。

输出记录 = 每 (查询, 槽位) 16 B（两个 int64：区间起点、终点；空槽 = (-1,-1)）。
"""
import io
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.dirname(HERE)
sys.argv = ['v2204_verify.py']
sys.path.insert(0, BUILD)
import importlib.util

spec = importlib.util.spec_from_file_location('v24', os.path.join(BUILD, 'v2204_verify.py'))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

row = [c for c in v.CASES40 if c[0] == 'dense-d2'][0]
name, n, m, d, k, r, f16, ign, same, hot, hit = row
args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
        '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
exP = v.compose40('C', v.K_PAR, 'P')
exN = v.compose40('C', v.K_NEW, 'N', instrument=True)
rp, sp, _smp, cm = v.run40(exP, name, args)
rn, sn, _smn, cmn = v.run40(exN, name, args)
print('P %d B / N %d B' % (len(rp), len(rn)))
print('N KWIN:', cmn)

R = 16
np_ = len(rp) // R
nn_ = len(rn) // R
print('记录数 P=%d N=%d（应各 = m*kk = %d）' % (np_, nn_, m * k))
rec = lambda buf, i: struct.unpack_from('<qq', buf, i * R)

bad = []
for i in range(min(np_, nn_)):
    a, b = rec(rp, i), rec(rn, i)
    if a != b:
        bad.append((i, a, b))
print('不同记录 %d 条' % len(bad))
seen = {}
for (i, a, b) in bad:
    qi, s = i // k, i % k
    seen.setdefault(qi, []).append((s, a, b))
print('涉及查询 %d 条: %s' % (len(seen), sorted(seen)[:12]))
for qi in sorted(seen)[:4]:
    items = seen[qi]
    pv = [rec(rp, qi * k + s) for s in range(k)]
    nv = [rec(rn, qi * k + s) for s in range(k)]
    pc = sum(1 for x in pv if x[0] >= 0)
    nc = sum(1 for x in nv if x[0] >= 0)
    print('  q%-5d 命中数 P=%d N=%d  首个不同槽=%d'
          % (qi, pc, nc, items[0][0]))
    print('     P[0:6] = %s' % (pv[:6],))
    print('     N[0:6] = %s' % (nv[:6],))
    if items[0][0] > 0:
        j = items[0][0]
        print('     P[j-2:j+3] = %s' % (pv[max(0, j - 2):j + 3],))
        print('     N[j-2:j+3] = %s' % (nv[max(0, j - 2):j + 3],))
    # N 的命中集是否是 P 的**前缀**？（前缀 ⇒ 只是补尾没触发/写少）
    pre = all(nv[s] == pv[s] for s in range(nc))
    print('     N 是 P 的前缀: %s ; N 的命中是否全在 P 里: %s'
          % (pre, set(nv[:nc]) <= set(pv[:pc])))
