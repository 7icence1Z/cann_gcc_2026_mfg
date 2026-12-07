# -*- coding: utf-8 -*-
"""修 PH 那行的转义：C 源码里要字面 `\n`（反斜杠 + n），不是真换行。"""
import io

p = 'build/uslean8/vsprobe.py'
s = io.open(p, encoding='utf-8', newline='').read()
i = s.index('PH i64')
j = s.index("M2 setv", i)
seg = s[i:j]
print('BEFORE', repr(seg[:140]))
bs = chr(92)
new_seg = ('PH i64=%lld i32=%lld fma=%lld' + bs + 'n",' + bs + "n'"
           + chr(10) + "    '            g_ph_i64, g_ph_i32, g_ph_fma);" + bs + "n'"
           + chr(10) + "    '    fprintf(stderr, \"")
s = s[:i] + new_seg + s[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
k = s.index('PH i64')
print('AFTER ', repr(s[k - 40:k + 190]))
