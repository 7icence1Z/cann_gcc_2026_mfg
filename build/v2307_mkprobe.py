# -*- coding: utf-8 -*-
"""[v2307] 生成 c6 机制探针（复用 v2304_probe.py，只换子包与输出目录）。"""
import io
import re

s = io.open('build/v2304_probe.py', encoding='utf-8').read()
par = re.search(r"^PARENT = '([^']+)'", s, re.M)
chi = re.search(r"^CHILD = '([^']+)'", s, re.M)
print('PARENT=%s CHILD=%s' % (par.group(1), chi.group(1)))
s = s.replace("CHILD = '%s'" % chi.group(1), "CHILD = 'v2307-c4c6-combo'")
s = s.replace("'v2304_probe_out'", "'v2307_probe_out'")
s = s.replace('build/v2304_probe.py', 'build/v2307_probe.py')
assert "CHILD = 'v2307-c4c6-combo'" in s and 'v2307_probe_out' in s
io.open('build/v2307_probe.py', 'w', encoding='utf-8', newline='\n').write(s)
m = re.search(r'CASES = \[(.*?)\n\]', s, re.S)
print('CASES:', m.group(1).strip()[:400])
