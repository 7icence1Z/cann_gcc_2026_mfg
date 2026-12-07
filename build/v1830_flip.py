# -*- coding: utf-8 -*-
# 把两条过时的 want_ok=0 翻成 1（n=8191/8192 在本包的 nmem = n+576 下占 ~163 KB < 188 KB，臂能进去）
import io
p = r'D:\cann_gcc_2026_mfg\build\v1830_ab.py'
s = io.open(p, encoding='utf-8', newline='').read()
pairs = [
    ("('c6-n8192-m1000-k16-r40-dense',   8192, 1000, 16, 40.0, 4, False, 18303, 0),",
     "('c6-n8192-m1000-k16-r40-dense',   8192, 1000, 16, 40.0, 4, False, 18303, 1),"),
    ("('nc-n8191-m400-k32',              8191, 400,  32, 3.5, 400, False, 18307, 0),",
     "('nc-n8191-m400-k32',              8191, 400,  32, 3.5, 400, False, 18307, 1),"),
]
for a, b in pairs:
    assert s.count(a) == 1, a
    s = s.replace(a, b, 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('want_ok flipped: 2')
