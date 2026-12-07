import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
L=io.open("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
pat=re.compile(r"(tot8i|kk8\s*=|kk8i\s*=|\btot8\b\s*=|const int32_t as\b|const int64_t as\b|\bas\s*=\s*\(|\bal\s*=|nq\s*=)")
for i in range(2305,2700):
    t=L[i]
    if not t.strip().startswith("//") and pat.search(t) and ("=" in t):
        print("%5d %s"%(i+1,t.rstrip()[:118]))
