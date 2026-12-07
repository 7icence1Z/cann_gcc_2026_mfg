# -*- coding: utf-8 -*-
import io

p = r'ops/radius/v1997-c6-sort32-anyk/NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()
rep = [
    ('**L2735–3560**（新增块', '**L2735–3558**（新增块'),
    ('函数体到 **L3557** `}`',
     '函数体到 **L3557** `}`（`#endif  // RADIUS_V1997` 在 L3558）'),
    ('（`static_assert`（L2836–2840）', '（`static_assert`（L2849–2853）'),
    ('并加 5 条 `static_assert`（L2836–2840）', '并加 5 条 `static_assert`（L2849–2853）'),
    ('| ② | **L4085–4087** |', '| ② | **L4085–4092** |'),
    # 末尾的 static_assert 片段放进 fenced block，标注行号
    ('```cpp\nstatic_assert(((V1997_oSCR + V1997_rSDST)', '```cpp  // 本文件 L2849–L2853\nstatic_assert(((V1997_oSCR + V1997_rSDST)'),
]
for a, b in rep:
    n = s.count(a)
    assert n <= 1, (a[:40], n)
    s = s.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
raw = io.open(p, 'rb').read()
print('NOTES.md', len(raw), 'B  CRLF=', raw.count(b'\r\n'), ' CR=', raw.count(b'\r'))
print('L2836 残留:', s.count('L2836'), ' L2849:', s.count('L2849'), ' L3558:', s.count('L3558'))
