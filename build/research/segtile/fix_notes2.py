# -*- coding: utf-8 -*-
"""把 NOTES.md 的 S2/S3 读数改成最新一次门禁的真实输出（幂等）。"""
import io

P = 'ops/radius/v334-segtile/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()

rep = [
    ('`S2` 8 文件齐备、合计 100730 B', '`S2` 8 文件齐备、合计 100511 B'),
    ('`S3` 相对 `v328` 只变 `op_kernel/radius.cpp`',
     '`S3` 相对 `v328` 只变 2 个文件（`NOTES.md` + `op_kernel/radius.cpp`，其余 7 个 md5 相同）'),
]
for a, b in rep:
    assert t.count(a) == 1, (a, t.count(a))
    t = t.replace(a, b)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
raw = open(P, 'rb').read()
print('ok bytes', len(raw), 'crlf', raw.count(b'\r\n'))
