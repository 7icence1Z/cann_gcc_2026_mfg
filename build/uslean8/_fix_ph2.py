# -*- coding: utf-8 -*-
"""PH 行需要 C 里的字面 `\n` ⇒ vsprobe.py 源码里必须是 **两个**反斜杠 + n。"""
import io

p = 'build/uslean8/vsprobe.py'
s = io.open(p, encoding='utf-8', newline='').read()
bs = chr(92)
i = s.index('PH i64')
j = s.index("M2 setv", i)
esc = bs + bs + 'n'                      # 源码里写 \\n
new_seg = ('PH i64=%lld i32=%lld fma=%lld' + esc + '",' + esc + "'"
           + chr(10) + "    '            g_ph_i64, g_ph_i32, g_ph_fma);" + esc + "'"
           + chr(10) + "    '    fprintf(stderr, \"")
s = s[:i] + new_seg + s[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
k = s.index('PH i64')
print('PH  :', repr(s[k:k + 60]))
m = s.index('M2 setv')
print('M2  :', repr(s[m:m + 40]), '<- 对照组')
print('CR', s.count(chr(13)))
