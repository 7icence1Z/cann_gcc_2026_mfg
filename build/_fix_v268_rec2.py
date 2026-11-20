# -*- coding: utf-8 -*-
"""Finish the NOTES.md corrections (the FIRE one already landed)."""
import io
import os

NOTES = os.path.join('ops', 'radius', 'v268-gated', 'NOTES.md')

def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()

def write(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)

t = read(NOTES)
n0 = t.count('`35.653` / `49.308`')
assert n0 == 1, n0
t = t.replace('`35.653` / `49.308`', '`35.653` / `39.31`')

old3 = '| 用例 2 耗时 | `12.280 µs` | `11.507 µs` | **`11.347 µs`** |'
new3 = '| 用例 2 耗时 | `12.280 µs` | `11.507` / `10.16 µs` | **`11.347 µs`** |'
assert old3 in t
t = t.replace(old3, new3)

old4 = '单核与多核在用例 2 上只差 **`0.77 µs`（6.7%）**，落在耗时噪声里 ⇒ **耗时不能判核数**；'
new4 = ('单核与多核在用例 2 上只差 **`0.77 µs`（6.7%）**；更要命的是**多核那两发自己就差 `1.35 µs`**'
        '（`11.507` vs `10.16`，8 文件逐字节相同）⇒ 本包的 `11.347` 正落在多核自身的噪声带里 ⇒ **耗时不能判核数**；')
assert old4 in t
t = t.replace(old4, new4)
write(NOTES, t)

t = read(NOTES)
ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
print('NOTES.md bytes=%d lines=%d ctrl=%d CR=%d' % (len(t.encode()), t.count('\n'), len(ctrl), t.count('\r')))
assert not ctrl and t.count('\r') == 0
for pat in ('49.308', '4.96', '__'):
    print('residual %-8s -> %d' % (pat, t.count(pat)))
print('OK')
