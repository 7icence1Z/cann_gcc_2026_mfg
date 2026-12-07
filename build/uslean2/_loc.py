# -*- coding: utf-8 -*-
"""在给定布局下跑父包/候选包，定位首个分歧槽位（平面/查询/槽）。"""
import io
import os
import subprocess
import sys

MINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_abi')
exeA, exeB = sys.argv[1], sys.argv[2]
caselen = int(sys.argv[3]) if len(sys.argv) > 3 else 60
outlen = int(sys.argv[4]) if len(sys.argv) > 4 else 6
k = int(sys.argv[5]) if len(sys.argv) > 5 else 32
m = int(sys.argv[6]) if len(sys.argv) > 6 else 15232

base = io.open(os.path.join(MINE, 'case.txt'), 'rb').read()
cp = os.path.join(MINE, 'L%d_%s.txt' % (caselen, 'c' * max(0, caselen - 8)))
io.open(cp, 'wb').write(base)
op = os.path.join(MINE, 'L%d_%s.txt' % (outlen, 'o' * max(0, outlen - 8)))
res = {}
for tag, exe in (('A', exeA), ('B', exeB)):
    p = subprocess.run([exe, cp, op, '1', '40', '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    res[tag] = io.open(op, 'rb').read() if p.returncode == 0 else b''
ta, tb = res['A'].split(), res['B'].split()
print('tokens A=%d B=%d' % (len(ta), len(tb)))
if not ta or not tb:
    raise SystemExit('CRASH')
E = int(ta[0])
d = [i - 1 for i in range(1, min(len(ta), len(tb))) if ta[i] != tb[i]]
print('diffs %d' % len(d))
if d:
    qs = sorted(set(t // k for t in d))
    print('query 数 %d，首个 %d，末个 %d' % (len(qs), qs[0], qs[-1]))
    for t in d[:12]:
        q, kk = t // k, t % k
        print('  tok %d  %s  q=%d slot=%d  A=%s B=%s'
              % (t, 'i' if q < m else 'j', q % m, kk, ta[t + 1].decode(), tb[t + 1].decode()))
    # 每查询差几个槽
    from collections import Counter
    c = Counter(t // k for t in d)
    print('  受影响查询数 %d，每查询最大差 %d，均值 %.2f'
          % (len(c), max(c.values()), sum(c.values()) / len(c)))
