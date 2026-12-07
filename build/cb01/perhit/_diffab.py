# -*- coding: utf-8 -*-
"""_diffab.py —— 解出 `_gate_fpga` 的 A/B 差异槽位（q, j, A 值, B 值）。"""
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8')
D = os.path.join(r'build', 'research', '2dtile', '_suite')
name = sys.argv[1] if len(sys.argv) > 1 else 'us-d3-k32-r200'
m, k = 75, 32
A = open(os.path.join(D, 'v1594-hitpad.%s.A.txt' % name), 'rb').read()
B = open(os.path.join(D, 'v1594-hitpad.%s.B.txt' % name), 'rb').read()
print('bytes A=%d B=%d' % (len(A), len(B)))
plane = m * k * 8
nA = struct.unpack('<%dq' % (len(A) // 8), A)
nB = struct.unpack('<%dq' % (len(B) // 8), B)
diffs = [i for i in range(len(nA)) if nA[i] != nB[i]]
print('差异槽数 = %d / %d' % (len(diffs), len(nA)))
o = []
for i in diffs[:24]:
    pl = i // (m * k)
    r = i % (m * k)
    q, j = r // k, r % k
    o.append('plane%d q=%d j=%d  A=%d  B=%d' % (pl, q, j, nA[i], nB[i]))
# 每查询命中数（从 A 的 u1 平面反读）
o.append('--- A 侧每查询有效槽数（u1 != -1）前 8 个 ---')
for q in range(min(8, m)):
    c = sum(1 for j in range(k) if nA[m * k + q * k + j] != -1)
    cB = sum(1 for j in range(k) if nB[m * k + q * k + j] != -1)
    o.append('q=%d  A=%d  B=%d' % (q, c, cB))
io.open(r'build\cb01\perhit\_diffab.txt', 'w', encoding='utf-8', newline=chr(10)).write(chr(10).join(o))
print('written')
