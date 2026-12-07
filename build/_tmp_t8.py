import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
k=io.open("ops/radius/v2158-us4-deep/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
for i,l in enumerate(k,1):
    if re.search(r"tot8|const int32_t rem|kk8 =", l) and i<2900:
        print("%5d %s"%(i,l.rstrip()[:150]))
