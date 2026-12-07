import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
k=io.open("ops/radius/v2158-us4-deep/op_kernel/radius.cpp",encoding="utf-8").read()
for s in ("uint64_t svA[4] = {0, 0, 0, 0};","Duplicate(o1i[rowOff + (uint32_t)tot2]","for (int64_t s = nSl; s < kk8; ++s)"):
    print(repr(s), k.count(s))
k2=k.split("\n")
for i,l in enumerate(k2,1):
    if "uint64_t svA[4]" in l:
        for j in range(i-4,i+3): print(j, k2[j-1].rstrip()[:140])
