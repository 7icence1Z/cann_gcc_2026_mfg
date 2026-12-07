import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
M=io.open("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
for i in range(2288,2900):
    t=M[i]
    if re.search(r"MTE2_V|mkpi|\bprow\b|lastb|kk8i = |const int32_t Tb|\bmkp\b",t):
        print("%5d|%s"%(i+1,t.rstrip()[:112]))
