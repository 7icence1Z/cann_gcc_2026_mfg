# -*- coding: utf-8 -*-
import io, re
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
pat = re.compile(r'\bfor\s*\(|\bDataCopy|\bGather\b|\bGatherMask|\bDuplicate\(|\bPipeBarrier|\bGetValue|\bSetValue|\bAdds\(|\bCast\b|Radius\w+\(')
skip = re.compile(r'^\s*//')
print("=== RadiusGlobalCSR 序言 L4198..L4927 的结构（只列循环/DMA/原语/函数调用） ===")
depth = 0
for i in range(4197, 4927):
    s = L[i]
    if skip.match(s):
        continue
    if pat.search(s):
        print("%5d | %s" % (i+1, s.strip()[:150]))
