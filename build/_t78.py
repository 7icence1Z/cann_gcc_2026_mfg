# -*- coding: utf-8 -*-
import io
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
print("== RadiusGlobalCSR 内部 (L4198-4890) 的 return false ==")
for i in range(4197, 4891):
    s = L[i]
    if "return false" in s:
        print("%5d | %s" % (i+1, s.strip()[:150]))
print()
print("== host 侧 USE_CSR / csr_shaped 判定 (op_host) ==")
H = io.open(r"ops\radius\v2335-us4-fma\op_host\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for i in range(60, 130):
    print("%5d | %s" % (i+1, H[i].rstrip()[:170]))
