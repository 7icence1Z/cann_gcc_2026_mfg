import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
M=io.open("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
for i in range(2288,2800):
    if re.search(r"\bscB\b",M[i]): print("%5d|%s"%(i+1,M[i].rstrip()[:112]))
