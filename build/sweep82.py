import io
p = "ops/radius/v114-suffixskip/op_kernel/radius.cpp"
L = io.open(p, encoding="utf-8").read().splitlines()
for n, s in enumerate(L):
    if 212 <= n <= 240: print(n+1, s.rstrip()[:112])
