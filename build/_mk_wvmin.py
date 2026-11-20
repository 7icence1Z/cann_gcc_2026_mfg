# -*- coding: utf-8 -*-
"""只改一件事：多批向量臂的进臂下限 `WV_MIN`。用于把「门槛」这一维单独打一发。

用法：python -B build/_mk_wvmin.py <base_pkg> <dst_pkg> <new_min>
  例：python -B build/_mk_wvmin.py v363-wrapvec v367-wrapfloor 1

为什么这值得单独一发：
  第 156 炮 `v363-wrapvec`（`WV_MIN = 256`）对 c2 是 **no-op**（20.353 → 20.020 µs，−1.6%，
  在噪声垫内）。两种解释互斥：
    H1 `n < 256` ⇒ 臂**根本没执行**（门槛挡掉）⇒ 拆门槛即可拿到 c2/c8；
    H2 `n ≥ 256` ⇒ 臂执行了但打不过标量链 ⇒ 多批这条线该关掉、转去打串行 GM 链。
  一发即可分开。小 n 与 fp16 的逐槽等价性已由 `build/_wv_equiv.py` 2400 轮验证（0 差异）。
"""
import io
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE, DST, NEWMIN = sys.argv[1], sys.argv[2], int(sys.argv[3])

src = os.path.join(OPS, BASE, 'op_kernel', 'radius.cpp')
t = io.open(src, encoding='utf-8', newline='').read()
assert '\r' not in t, 'CRLF in base'
n0 = len(t.encode('utf-8'))

import re
m = re.search(r'constexpr int64_t WV_MIN = (\d+);[^\n]*\n', t)
assert m, 'WV_MIN 定义行没找到'
old = m.group(1)
assert int(old) != NEWMIN, 'WV_MIN 已经是 %d，没必要再造' % NEWMIN
newline = ('constexpr int64_t WV_MIN = %d;   // [拆门槛] 原 %s。第 156 炮对 c2 no-op ⇒ H1（n<256，臂没执行）'
           '与 H2（臂执行了但无用）互斥，本包用一发分开它们。\n' % (NEWMIN, old))
t = t[:m.start()] + newline + t[m.end():]

assert ('WV_MIN = %d;' % NEWMIN) in t
assert t.count('a.n >= WV_MIN') == 1, t.count('a.n >= WV_MIN')
assert '\r' not in t
bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad[:5]
for w in ('PRINTF', 'getenv'):
    assert w not in t, w

out = os.path.join(OPS, DST)
os.makedirs(os.path.join(out, 'op_kernel'), exist_ok=True)
os.makedirs(os.path.join(out, 'op_host'), exist_ok=True)
data = t.encode('utf-8')
io.open(os.path.join(out, 'op_kernel', 'radius.cpp'), 'wb').write(data)
for rel in ('op_host', 'op_kernel'):
    for fn in os.listdir(os.path.join(OPS, BASE, rel)):
        if rel == 'op_kernel' and fn == 'radius.cpp':
            continue
        io.open(os.path.join(out, rel, fn), 'wb').write(
            io.open(os.path.join(OPS, BASE, rel, fn), 'rb').read())
for fn in ('CMakeLists.txt', 'README.md'):
    p = os.path.join(OPS, BASE, fn)
    if os.path.exists(p):
        io.open(os.path.join(out, fn), 'wb').write(io.open(p, 'rb').read())

print('BASE=%s  DST=%s  WV_MIN %s -> %d' % (BASE, DST, old, NEWMIN))
print('kernel %d B / %d lines  md5 %s  (%+d B)' % (
    len(data), t.count('\n') + 1, hashlib.md5(data).hexdigest().upper(), len(data) - n0))
