# -*- coding: utf-8 -*-
"""把 PH 打印从 TOTAL_NEW 里整行删掉（它已被我搞乱），改为并入已经工作的 MK 行。"""
import io

p = 'build/uslean8/vsprobe.py'
s = io.open(p, encoding='utf-8', newline='').read()
lines = s.split(chr(10))

# 1) 删掉所有含 'PH i64' 或 孤立的 'fprintf(stderr, "' 起始残片
out = []
drop_until_m2 = False
for ln in lines:
    if 'PH i64' in ln:
        drop_until_m2 = True
        continue
    if drop_until_m2:
        if 'M2 setv' in ln:
            drop_until_m2 = False
            out.append(ln)
        continue
    out.append(ln)
s = chr(10).join(out)

# 2) MK 行加三个幻影计数
old_fmt = 'm4=%lld m5=%lld'
assert s.count(old_fmt) == 1, s.count(old_fmt)
s = s.replace(old_fmt, 'm4=%lld m5=%lld ph1=%lld ph2=%lld ph3=%lld')
old_args = "'            g_mark[0], g_mark[1], g_mark[2], g_mark[3], g_mark[4], g_mark[5]);"
assert s.count(old_args) == 1
s = s.replace(old_args,
              "'            g_mark[0], g_mark[1], g_mark[2], g_mark[3], g_mark[4], g_mark[5],"
              " g_ph_i64, g_ph_i32, g_ph_fma);")
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('CR', s.count(chr(13)), 'PH lines', s.count('PH i64'))
k = s.index('MK m0')
print(repr(s[k - 40:k + 160]))
