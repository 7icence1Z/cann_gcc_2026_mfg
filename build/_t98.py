# -*- coding: utf-8 -*-
import io, re
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for i, s in enumerate(L):
    if re.search(r'pcap\s*=|ppi|ppz\s*\[|struct RadiusCsrUB', s) and not s.strip().startswith('//'):
        print("%5d | %s" % (i+1, s.rstrip()[:150]))
