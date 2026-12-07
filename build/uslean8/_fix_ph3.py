# -*- coding: utf-8 -*-
"""PH 片段转义修正（第三版）。
vsprobe.py 里每个 TOTAL 片段是单引号字符串：
  · C 里的换行转义  ⇒ 源码写 \\n（反斜杠 反斜杠 n）
  · 语句之间的真换行 ⇒ 源码写 \n（反斜杠 n）
"""
import io

p = 'build/uslean8/vsprobe.py'
s = io.open(p, encoding='utf-8', newline='').read()
bs = chr(92)
CC = bs + bs + 'n'          # 源码 \\n  → C 的换行转义
SEP = bs + 'n'              # 源码 \n   → C 的真换行
i = s.index('PH i64')
j = s.index("M2 setv", i)
frag = ("'    fprintf(stderr, \"PH i64=%lld i32=%lld fma=%lld" + CC + '\",' + SEP + "'"
        + chr(10) + "    '            g_ph_i64, g_ph_i32, g_ph_fma);" + CC + "'"
        + chr(10) + "    '    fprintf(stderr, \"")
s = s[:i] + frag + s[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
k = s.index('PH i64')
print(repr(s[k - 20:k + 200]))
print('CR', s.count(chr(13)))
