import io
p = "ops/radius/v150-fp16arith/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
n = s.count("d2 <= r2")
print("d2<=r2 sites:", n)
L = s.splitlines()
for k, ln in enumerate(L):
    if "d2 <= r2" in ln or ("const float r2" in ln) or ("float r2" in ln and "(" in ln):
        print(k+1, ln.rstrip()[:120])
