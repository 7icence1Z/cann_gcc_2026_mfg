# -*- coding: utf-8 -*-
"""把 NOTES.md 里两跑之前写下的单次读数归一成区间（避免只引一次跑的绝对值）。"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
P = os.path.join(ROOT, 'ops', 'radius', 'v2223-c4c5-break', 'NOTES.md')
t = io.open(P, encoding='utf-8', newline='').read()
pairs = [
    ('**≈630 条查询/核**（§6 实测 `qs/40 = 25226/40`）⇒ **4.66 k cycle ≈ 2.59 µs**',
     '**≈621~630 条查询/核**（§6 实测 `qs/40 = 24855..25226 / 40`）⇒ **4.60~4.66 k cycle ≈ 2.55~2.59 µs**'),
    ('`consec = 0/2023`（c5 也只 2/1925）', '`consec = 0 / 1989..2023`（c5 也只 2/1925）'),
    ('§6 `consec = 0/2023`', '§6 `consec = 0 / 1989..2023`'),
    ('`630 条查询 × 253 cycle = 159 k cycle ≈ 88 µs`',
     '`621~630 条查询 × 253 cycle = 157~159 k cycle ≈ 87~88 µs`'),
]
for a, b in pairs:
    assert t.count(a) == 1, (a[:60], t.count(a))
    t = t.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
raw = io.open(P, 'rb').read()
print('ok  %d B  CR=%d  LF=%d' % (len(raw), raw.count(b'\r'), raw.count(b'\n')))
