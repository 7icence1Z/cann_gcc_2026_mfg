# -*- coding: utf-8 -*-
import io, re
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for i in range(3405, 3445):
    s = L[i]
    if re.search(r'pcap|ppz|ppx|ppj|pA|PoolCap|kPoolCap', s):
        print("%5d | %s" % (i+1, s.rstrip()[:150]))
