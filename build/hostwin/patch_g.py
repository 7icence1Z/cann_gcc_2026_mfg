# -*- coding: utf-8 -*-
"""把 build/hostwin/g_section_tmpl.md 拼进 report_extra.py 的 G_TMPL（幂等）。"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, 'report_extra.py')
MD = os.path.join(HERE, 'g_section_tmpl.md')
Q3 = chr(39) * 3

s = io.open(P, encoding='utf-8').read()
i = s.find("G_TMPL = u'''")
if i < 0:
    raise SystemExit('找不到 G_TMPL 起点')
j = s.find(chr(10) + Q3, i)
if j < i:
    raise SystemExit('找不到 G_TMPL 终点')
md = io.open(MD, encoding='utf-8').read().rstrip('\n') + '\n'
if Q3 in md:
    raise SystemExit('模板里出现三引号，无法内联')
new = "G_TMPL = u'''" + '\n' + md + Q3
s = s[:i] + new + s[j + 4:]
old_call = 'out += G_TMPL % bench'
if old_call in s:
    s = s.replace(old_call, "out += G_TMPL.replace('{BENCH}', bench)")
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched report_extra.py -> %d B' % len(s.encode('utf-8')))
