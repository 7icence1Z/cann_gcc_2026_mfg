import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
for pkg in ("v2154-us4-turbo","v2158-us4-deep"):
    k=io.open("ops/radius/%s/op_kernel/radius.cpp"%pkg,encoding="utf-8").read().split("\n")
    print("=== ",pkg)
    for i,l in enumerate(k,1):
        if 2200<=i<=3000 and re.search(r"Duplicate\(o1i|o1i, \(int32_t\)-1|o1i\.SetValue", l):
            print("  %5d %s"%(i,l.strip()[:130]))
