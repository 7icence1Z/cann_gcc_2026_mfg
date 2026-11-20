# -*- coding: utf-8 -*-
"""让 build/radius_selftest.py 支持 v17a 的 RadiusProbeR2 门：检测到该函数就把它接进驱动。"""
import io

P = 'build/radius_selftest.py'
s = io.open(P, encoding='utf-8').read()

A = "    a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;"
B = ("    a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;\n"
     "    a.r2 = SELFTEST_PROBE_R2(a.r2, c.ign);")
if A not in s:
    raise SystemExit('MISS r2 行')
s = s.replace(A, B, 1)

# 生成时：CORE 里有 RadiusProbeR2 就接真的那个，否则用恒等
A2 = "    text = (PRELUDE\n"
B2 = ("    probe = ('#define SELFTEST_PROBE_R2(r, ig) RadiusProbeR2((r), (ig))'\n"
      "             if 'RadiusProbeR2' in core else\n"
      "             '#define SELFTEST_PROBE_R2(r, ig) (r)')\n"
      "    text = (PRELUDE + probe + '\\n'\n")
if A2 not in s:
    raise SystemExit('MISS text= 行')
s = s.replace(A2, B2, 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('selftest probe hook ok')
