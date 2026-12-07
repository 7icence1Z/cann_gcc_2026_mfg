# -*- coding: utf-8 -*-
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
s = io.open(r'D:\cann_gcc_2026_mfg\ops\radius\v561-bare\NOTES.md', encoding='utf-8', newline='').read()
pat = r'(15\.4|9\.16|fx1|fx2|地板|结构税|判题空核|空核|µs)'
for i, l in enumerate(s.split('\n'), 1):
    if re.search(pat, l):
        print(i, l.rstrip()[:200])
