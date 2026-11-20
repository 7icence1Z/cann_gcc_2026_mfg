import io
p = "ops/radius/v144-padprobe/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
L = s.splitlines()
print("SIG L117-120:")
for n in range(116, 121): print(n+1, L[n].rstrip()[:130])
