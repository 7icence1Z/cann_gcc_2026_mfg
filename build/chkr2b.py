import io
p = "ops/radius/v150-fp16arith/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
L = s.splitlines()
for k in range(186, 206):
    if k < len(L): print(k+1, L[k].rstrip()[:120])
