# -*- coding: utf-8 -*-
import io
import re
s = io.open(r'D:\cann_gcc_2026_mfg\build\v2202_suite\run_suite.py',
            encoding='utf-8', newline='').read()
names = sorted(set(re.findall(r"'(c4-[a-z0-9\-]+)'", s) + re.findall(r"'(csr-c4[a-z0-9\-]+)'", s)))
print(len(names))
for x in names:
    print(x)
