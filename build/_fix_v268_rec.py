# -*- coding: utf-8 -*-
"""Correct three factual slips in the §4.50 / NOTES §7 record:
  1) an invented per-case timing list (the judge gives NO times for Skipped cases),
  2) v218's second case-1 time quoted as 49.308 (that is v261's) -> real value 39.31,
  3) the case-2 'multi-core' time is not a single point: v218's two byte-identical
     shots differ by 1.35 us (11.507 vs 10.16), which is the real reason timing
     cannot identify the core count.
"""
import io
import os

def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()

def write(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)

def qc(tag, p):
    t = read(p)
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%-28s bytes=%-7d ctrl=%d CR=%d' % (tag, len(t.encode()), len(ctrl), t.count('\r')))
    assert not ctrl and t.count('\r') == 0

FIRE = os.path.join('build', 'overnight', 'FIRE_1118.md')
NOTES = os.path.join('ops', 'radius', 'v268-gated', 'NOTES.md')

# ---------------- FIRE_1118.md ----------------
t = read(FIRE)
old = '（**不是 TLE**）。用时 `38.281 / 11.347 / 4.96 / 8.23 / 7.13 / 7.14 / 4.90 / 4.97 µs`。'
new = '（**不是 TLE**）。用例 3–8 判题只给 `Skipped`、**不给耗时**；本节不写它们的用时。'
assert old in t
t = t.replace(old, new)

old2 = '（`v218` 两发 `35.653` / `49.308`）'
new2 = '（`v218` 两发 `35.653` / `39.31`）'
assert old2 in t, 'v218 case1 quote not found in FIRE'
t = t.replace(old2, new2)
write(FIRE, t)
qc('FIRE_1118.md', FIRE)

# ---------------- NOTES.md ----------------
t = read(NOTES)
assert old2 in t, 'v218 case1 quote not found in NOTES'
t = t.replace(old2, new2)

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
qc('NOTES.md', NOTES)
print('fixed')
