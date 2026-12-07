
import re,glob,os
pkgs=["v2390-msfloor","v2393-nohist","v2398-poolzero","v2523-c4dbl"]
for p in pkgs:
    f=r"ops/radius/%s/op_kernel/radius.cpp"%p
    if not os.path.exists(f): print("MISSING",f); continue
    t=open(f,encoding="utf-8",newline="").read(); L=t.split("\n")
    print("=====",p,"lines",len(L),"B",len(t.encode()))
    for i,l in enumerate(L):
        if re.search(r"a\.m\s*[<>]=?\s*\d|\bm\s*>=\s*4096|\bm\s*>\s*1600|\bk>=64|k\s*>=\s*64u", l) and ("return false" in l or "if" in l):
            print(i+1, l.strip()[:150])
