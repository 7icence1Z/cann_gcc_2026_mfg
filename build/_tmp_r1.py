import io,sys
sys.stdout.reconfigure(encoding="utf-8")
L=io.open("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
def show(a,b):
    print("-------- L%d-%d"%(a,b))
    for i in range(a-1,b):
        st=L[i].strip()
        if not st or st.startswith("//"): continue
        print("%5d %s"%(i+1,L[i].rstrip()[:116]))
show(2730,2800)
