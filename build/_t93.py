# -*- coding: utf-8 -*-
import io, re
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
pat = re.compile(r'\bsCnt\b|\bcst\b|\bsCell\b|\bnsl\b|\bcOff\b')
for i in range(4955, 5095):
    s = L[i]
    if pat.search(s) and not s.strip().startswith('//'):
        print("%5d | %s" % (i+1, s.rstrip()[:158]))
