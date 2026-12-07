# -*- coding: utf-8 -*-
import io
P = r'build\v2270_c6run.py'
s = io.open(P, encoding='utf-8', newline='').read()
old = "ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))"
new = "ROOT = r'D:\\cann_gcc_2026_mfg'"
assert s.count(old) == 1
io.open(P, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new))
print('ROOT fixed')
