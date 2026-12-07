import io,sys,re,difflib
sys.stdout.reconfigure(encoding="utf-8")
A=io.open("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
B=io.open("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
# 1) UB 布局常量是否一致
def layout(L):
    return [l.strip() for l in L if re.search(r"constexpr uint32_t (o[A-Z0-9]+|uEnd|NBB|NB)\s*=", l)]
la,lb=layout(A),layout(B)
print("layout lines %d vs %d  identical=%s"%(len(la),len(lb),la==lb))
# 2) cS / tmpf / o0i / o1i 声明
for nm,L in (("2136",A),("2154",B)):
    print("=== "+nm)
    for i,l in enumerate(L,1):
        if re.search(r"LocalTensor<\w+>\s+(cS|tmpf|tmpi|ft|fti|o[01]i|qvi|ixf|ixi32)\b", l):
            print("  %5d %s"%(i,l.strip()[:120]))
