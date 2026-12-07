import io,re,sys
sys.stdout.reconfigure(encoding="utf-8")
k=io.open("ops/radius/v2158-us4-deep/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
for i,l in enumerate(k,1):
    if 2480<=i<=2570 and re.search(r"\b(as|al|nvu)\b\s*=",l): print(i,l.rstrip()[:170])
