
import os
for p in ["v2393-nohist","v2398-poolzero","v2390-msfloor"]:
    f=r"ops/radius/%s/op_kernel/radius.cpp"%p
    t=open(f,encoding="utf-8",newline="").read(); L=t.split("\n")
    print("=====",p)
    for i,l in enumerate(L):
        if "16384" in l or "1600" in l:
            print(i+1, l.strip()[:160])
