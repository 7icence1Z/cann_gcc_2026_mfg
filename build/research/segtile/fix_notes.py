# -*- coding: utf-8 -*-
"""把 NOTES.md 里两处行号与文件面口径改对（幂等）。"""
import io

P = 'ops/radius/v334-segtile/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()

rep = [
    ('`radius.cpp:938`（`idx.SetValue`', '`radius.cpp:927`（`idx.SetValue`'),
    ('`radius.cpp:1100-1106`（标量门读 `gg`）', '`radius.cpp:1104-1110`（标量门读 `gg`）'),
    ('门读的短路写法（`radius.cpp:1100-1106`）', '门读的短路写法（`radius.cpp:1104-1110`）'),
    ('`S2` 4 文件 / 上传面合计 100730 B', '`S2` 8 文件齐备、合计 100730 B'),
    ('`op_host/radius.cpp`、`op_host/CMakeLists.txt`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`、\n'
     '`op_kernel/CMakeLists.txt`、`_template.json`、`BUILD.md` 全部 md5 相同；',
     '`op_host/radius.cpp`、`op_host/CMakeLists.txt`、`op_kernel/CMakeLists.txt`、`op_kernel/radius_tiling.h`、\n'
     '`op_kernel/tiling_key_radius.h`、`README.md`、`CMakeLists.txt` 共 **7 个** md5 相同\n'
     '（`op_host/CMakeLists.txt` 里的 24 处 CRLF 是 `v328` 就有的，不动）；'),
]
for a, b in rep:
    assert t.count(a) == 1, (a, t.count(a))
    t = t.replace(a, b)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
raw = open(P, 'rb').read()
print('ok bytes', len(raw), 'crlf', raw.count(b'\r\n'))
