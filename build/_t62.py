# -*- coding: utf-8 -*-
import io
p = r"ops\radius\v2345-veccost\op_host\radius.cpp"
L = io.open(p, encoding="utf-8", newline="").read().split("\n")
print("host %d 行" % len(L))
for i, s in enumerate(L, 1):
    if "probeMode" in s or "probe" in s.lower():
        print("%4d | %s" % (i, s.rstrip()[:170]))
print("---- kernel 侧 ----")
K = io.open(r"ops\radius\v2345-veccost\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
n = 0
for i, s in enumerate(K, 1):
    if "probeMode" in s:
        print("%4d | %s" % (i, s.rstrip()[:170]))
        n += 1
        if n > 30:
            break
