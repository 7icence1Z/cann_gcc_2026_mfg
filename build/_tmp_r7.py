import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
for p in ("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp","ops/radius/v2163-us4-clean/op_kernel/radius.cpp"):
    s=io.open(p,encoding="utf-8").read().split("\n")
    print("####",p)
    for i,t in enumerate(s):
        if "uint16_t" in t or re.search(r"\bOr\(",t): print("%5d|%s"%(i+1,t.strip()[:104]))
