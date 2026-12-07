import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
M=io.open("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
for a,b in ((2650,2680),(2707,2730),(2758,2772),(2816,2840)):
    print("==== v2136 L%d-%d"%(a,b))
    for i in range(a-1,b): print("%5d|%s"%(i+1,M[i].rstrip()))
L=io.open("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
print("==== v2154 qvi/mkpi/MTE2_V")
for i,t in enumerate(L):
    if re.search(r"qvi|mkpi|MTE2_V|v2154 · 刀 3",t): print("%5d|%s"%(i+1,t.rstrip()[:110]))
