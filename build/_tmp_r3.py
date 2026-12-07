import io,sys
sys.stdout.reconfigure(encoding="utf-8")
L=io.open("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
M=io.open("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
print("==== v2154 L2694-2745")
for i in range(2693,2745):
    st=L[i].strip()
    if not st or st.startswith("//"): continue
    print("%5d %s"%(i+1,L[i].rstrip()[:112]))
print("==== v2136 L2694-2718")
for i in range(2693,2718):
    st=M[i].strip()
    if not st or st.startswith("//"): continue
    print("%5d %s"%(i+1,M[i].rstrip()[:112]))
