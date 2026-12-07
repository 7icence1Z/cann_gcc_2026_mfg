# -*- coding: utf-8 -*-
"""把 build/v2289_gate.py fork 成 build/v2290_gate.py（只换包名与标题）。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
src = os.path.join(ROOT, 'build', 'v2289_gate.py')
dst = os.path.join(ROOT, 'build', 'v2290_gate.py')
s = io.open(src, encoding='utf-8').read()
old_pkg = "PKG = argv[0] if argv else 'v2289-c6-xstrip'"
new_pkg = "PKG = argv[0] if argv else 'v2290-c6xst-cap4k'"
assert s.count(old_pkg) == 1
s = s.replace(old_pkg, new_pkg)
s = s.replace('v2289 专用语义门禁', 'v2290 专用语义门禁')
s = s.replace('build/v2289_gate.py', 'build/v2290_gate.py')
s = s.replace("print('== v2289 门禁", "print('== v2290 门禁")
io.open(dst, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote', dst, len(s))
