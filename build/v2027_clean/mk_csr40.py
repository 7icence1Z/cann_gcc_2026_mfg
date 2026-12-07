# -*- coding: utf-8 -*-
import io, os, shutil

src = r"build\v2026_grand\test_csr40.py"
dst = r"build\v2027_clean\test_csr40.py"
os.makedirs(r"build\v2027_clean", exist_ok=True)
shutil.copyfile(src, dst)
s = io.open(dst, encoding='utf-8').read()
assert s.count("PKG = 'v2026-grand-us4-csr'") == 1, 'PKG 锚点不唯一'
s = s.replace("PKG = 'v2026-grand-us4-csr'", "PKG = 'v2027-clean-sched1'")
io.open(dst, 'w', encoding='utf-8', newline='\n').write(s)
print('test_csr40.py 副本已改写 PKG -> v2027-clean-sched1')
