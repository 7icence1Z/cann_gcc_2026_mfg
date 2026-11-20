import io
p = "ops/radius/v144-padprobe/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
L = s.splitlines()
for n, ln in enumerate(L):
    if "RadiusScanQuery" in ln: print(n+1, ln.strip()[:150])
